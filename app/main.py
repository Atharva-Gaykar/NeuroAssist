from fastapi import FastAPI, Request, Form, UploadFile, File, HTTPException , Depends
from fastapi.sse import EventSourceResponse, ServerSentEvent
import uvicorn
import logging
import traceback
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional
from fastapi.sse import EventSourceResponse
from contextlib import asynccontextmanager
import numpy as np
import asyncio
from langchain_core.messages import HumanMessage, AIMessage
import os
import markdown
from sqlalchemy.ext.asyncio import AsyncSession
from app.database.connection import SessionLocal, get_db
from app.core.auth import  create_access_token, hash_password, verify_password,get_current_patient
from app.database.crud import ( get_patient_by_email,create_patient,update_patient_data)
import uuid
from app.database.models import Patient
from pathlib import Path
from datetime import datetime
from app.core.config import settings
import io
from app.database.connection import pool
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from collections.abc import AsyncIterable
from slowapi import Limiter
import redis.asyncio as redis 
from app.aigraph.graph import get_compiled_graph
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from fastapi.responses import JSONResponse
from app.core.schemas import TokenResponse, ChatRequest
from app.aigraph.helpers import get_graph_input, initialize_patient_graph_state
from app.objectstore.s3 import presigned_upload_url, PresignRequest,sign_put



logger = logging.getLogger(__name__)

limiter=Limiter(key_func=get_remote_address)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Open the database connection pool
    await pool.open()

    # Initialize the graph with a checkpointer
    checkpointer = AsyncPostgresSaver(pool)
    
    # Initialize the graph
    app.state.graph = get_compiled_graph(checkpointer)

    # To use rate limiting feature
    app.state.limiter=limiter
     # To use rate limiting feature
    app.add_exception_handler(
        RateLimitExceeded,
        lambda request, exc: JSONResponse(status_code=429, content={"detail": "Rate limit exceeded"}),
    )

    # Redis connection
    app.state.redis = redis.Redis.from_url(settings.REDIS_URL, decode_responses=True)
    yield


    # Close the database connection pool

    await app.state.redis.aclose
    await pool.close()




app = FastAPI(title="NeuroAssist", lifespan=lifespan)


# To configure CORS (Cross-Origin Resource Sharing)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# User registration endpoint
@app.post("/api/register")
@limiter.limit("2/minute")
async def register_patient(
    request: Request,
    username: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    city: str = Form(...),
    state: str = Form(...),
    country: str = Form(...),
    db: AsyncSession = Depends(get_db),
):
    """
    Registers a new patient.

    Uses Multipart Form Data because an MRI image is uploaded.
    """

    try:

        # Check whether email already exists

        existing_patient = await get_patient_by_email(db, email)

        if existing_patient:
            raise HTTPException(
                status_code=400,
                detail="Email already registered",
            )


        patient_data = {
            "username": username,
            "email": email,
            "password": hash_password(password[:72]),
            "city": city,
            "state": state,
            "country": country,
        }



        new_patient = await create_patient(
            db=db,
            patient_data=patient_data,
        )

        token = create_access_token(
                    {
                        "patient_uuid": new_patient.patient_uuid,
                    }
                )


        
        return {
            "success": True,
            "token": token,
            "patient": {
                "username": new_patient.username,
            },
        }

    except HTTPException:
        raise

    except Exception as e:
        traceback.print_exc()

        print(f"[REGISTER ERROR] {e}")

        raise HTTPException(
            status_code=500,
            detail=str(e),
        )


# sign_in Endpoint
@app.post("/api/signin")
@limiter.limit("2/minute")
async def sign_in(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    db: AsyncSession = Depends(get_db)
):
    user = await get_patient_by_email(db, email)

    if not user:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    if not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    token = create_access_token({
        "patient_uuid": user.patient_uuid,
    })

    return {
        "success": True,
        "token": token,
        "patient": {
            "id": user.id,
            "username": user.username,
            "tumor_type": user.tumor_type
        }
    }

# Endpoint to send presigned upload URL for MRI scans to S3

URL_EXPIRES = 300     # presigned URL validity (s)
TASK_TTL = 900        # pending record lifetime (s)
MAX_RESENDS = 2


def get_redis(request: Request) -> redis.Redis:
    return request.app.state.redis


def task_key(task_id: str) -> str:
    return f"task:{task_id}"


@app.post("/api/presigned-upload-url")
@limiter.limit("3/minute")
async def send_presigned_upload_url(
    request: Request,
    req: PresignRequest,
    patient: Patient = Depends(get_current_patient),
    r: redis.Redis = Depends(get_redis),
):
    if patient.tumor_type is not None:
        raise HTTPException(409, "MRI already processed")

    task_id = uuid.uuid4().hex
    res = await presigned_upload_url(str(patient.patient_uuid), req, task_id)

    key = task_key(task_id)

    await r.hset(key, mapping={
        "status": "PENDING_UPLOAD",
        "patient_uuid": str(patient.patient_uuid),
        "file_key": res["file_key"],
        "content_type": req.content_type,
        "resends": 0,
    })
    await r.expire(key, TASK_TTL)

    return {
        "task_id": task_id,
        "upload_url": res["upload_url"],
        "file_key": res["file_key"],
        "content_type": req.content_type,
    }


@app.post("/api/presigned-upload-url/{task_id}/resend")
@limiter.limit("5/minute")
async def resend_presigned_upload_url(
    request: Request,
    task_id: str,
    patient: Patient = Depends(get_current_patient),
    r: redis.Redis = Depends(get_redis),
):
    key = task_key(task_id)
    task = await r.hgetall(key)

    # same 404 for missing and not-yours, so task ids can't be probed
    if not task or task["patient_uuid"] != str(patient.patient_uuid):
        raise HTTPException(404, "Task not found or expired")
    if task["status"] != "PENDING_UPLOAD":
        raise HTTPException(409, f"Task is already {task['status']}")
    if await r.hincrby(key, "resends", 1) > MAX_RESENDS:
        raise HTTPException(429, "Resend limit reached, start a new upload")
    
    res = await sign_put(task["file_key"], task["content_type"])
    await r.expire(key, TASK_TTL)  # extend the window

    return {
        "task_id": task_id,
        "upload_url": res["upload_url"],
        "file_key": task["file_key"],
        "content_type": task["content_type"],
    }



  # This should be done after classification is done

        # user_chat_thread = uuid.uuid4()

        
        # graph = app.state.graph

        # await initialize_patient_graph_state(
        #     graph=graph,
        #     patient=new_patient,
        # )

    
        #  Return registration response

    
# To gt patient chat history
@app.get("/api/patient/info")
async def get_patient_profile(patient: Patient = Depends(get_current_patient)):
    """Returns profile for the currently logged-in user"""
    return {
        "success": True,
        "patient": {
            "id": patient.id,
            "username": patient.username,
            "email": patient.email,
            "city": patient.city,
            "tumor_type": patient.tumor_type
        }
    }


# this endpoint will be used for polling the status of the classification task

@app.get("/api/get-status/{task_id}")
@limiter.limit("60/minute")
async def get_classification_status(
    request: Request,
    task_id: str,
    patient: Patient = Depends(get_current_patient),
    r: redis.Redis = Depends(get_redis),
    db: AsyncSession = Depends(get_db),
):
    task = await r.hgetall(task_key(task_id))

    # hash expired, but the scan was already processed: the DB is the source of truth
    if not task:
        if patient.tumor_type is not None:
            return {"task_id": task_id, "status": "DONE", "tumor_type": patient.tumor_type}
        raise HTTPException(404, "Task not found or expired")

    # same 404 for "not yours", so task ids can't be probed
    if task.get("patient_uuid") != str(patient.patient_uuid):
        raise HTTPException(404, "Task not found or expired")

    status = task["status"]
    out = {"task_id": task_id, "status": status}

    if status == "FAILED":
        out["detail"] = "Classification failed, please upload again"

    elif status == "DONE":
        tumor_type = task.get("tumor_type")
        if not tumor_type:
            logger.error("task %s is DONE with no tumor_type", task_id)
            raise HTTPException(500, "Result unavailable, please try again")

        saved = await update_patient_data(db, patient.patient_uuid, tumor_type, task["file_key"])

        # only the first poll that wins the claim initializes the graph
        if saved is not None:
            try:
                await initialize_patient_graph_state(graph=request.app.state.graph, patient=saved)
            except Exception:
                logger.exception("graph init failed for patient %s", patient.patient_uuid)

        out["tumor_type"] = tumor_type

    return out
                              
                        
@app.post(
    "/api/chat/message",
    response_class=EventSourceResponse
)
@limiter.limit("3/second")
async def chat_message(
    request: Request,
    chat_request: ChatRequest,
    patient: Patient = Depends(get_current_patient),
    db: AsyncSession = Depends(get_db),
  
) -> AsyncIterable[ServerSentEvent]:

    graph = getattr(
        request.app.state,
        "graph",
        None
    )

    if graph is None:
        raise HTTPException(
            status_code=503,
            detail="Chat service is not available right now."
        )

    # Validate message
    if (
        not chat_request.message
        or not chat_request.message.strip()
    ):
        raise HTTPException(
            status_code=400,
            detail="Message cannot be empty."
        )

    # Get user's persistent chat thread
    patient_chat_thread = patient.user_chat_thread

    # Build graph input
    graph_input = get_graph_input(
        patient,
        chat_request
    )

    # LangGraph configuration
    config = {
        "configurable": {
            "user_id": patient.patient_uuid,
            "thread_id": str(patient_chat_thread),
        }
    }

    try:

        async for event in graph.astream_events(
            graph_input,
            config=config,
            version="v2"
        ):

            # Stop processing if client disconnects
            if await request.is_disconnected():

                logger.info(
                    "Client disconnected for user_id=%s, thread_id=%s",
                    patient.id,
                    patient_chat_thread,
                )

                break

            kind = event.get("event")

            # Only stream tokens generated by chat_node
            if (
                kind == "on_chat_model_stream"
                and event.get(
                    "metadata",
                    {}
                ).get("langgraph_node") == "chat_node"
            ):

                chunk = event.get(
                    "data",
                    {}
                ).get("chunk")

                if chunk and chunk.content:

                    yield ServerSentEvent(
                        event="token",
                        data={
                            "text": chunk.content
                        }
                    )

        # Send completion event
        yield ServerSentEvent(
            event="end",
            data={
                "status": "completed"
            }
        )

    except asyncio.CancelledError:

        logger.info(
            "Client disconnected during streaming "
            "for user_id=%s, thread_id=%s",
            patient.id,
            patient_chat_thread,
        )

        raise

    except Exception:

        logger.exception(
            "Streaming chat pipeline failed for user_id=%s, thread_id=%s",
            patient.id,
            patient_chat_thread,
        )

        yield ServerSentEvent(
            event="error",
            data={
                "message": "Error generating response"
            }
        )
         




if __name__ == "__main__":
    import sys
    import asyncio

    # Apply the event loop policy fix for Windows execution
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    # Point Uvicorn to your actual module path (app.testgraph) instead of "main"
    uvicorn.run("app.main:app", host="127.0.0.1", port=8500)



# ServerSentEvent
# ServerSentEvent is an object that lets you define the data and SSE-specific fields of an event.
# Instead of yielding just an Item, you yield a ServerSentEvent object that contains the item and additional metadata.