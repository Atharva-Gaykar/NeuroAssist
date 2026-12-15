import os
from pathlib import Path
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent.parent

class Settings(BaseSettings):
    # --- Project Metadata ---
    PROJECT_NAME: str = "Brain Tumor Project"
    
    # --- API Keys  ---
    COHERE_API_KEY: str
    SERP_API_KEY: str
    GROQ_API_KEY: str
    SECRET_KEY: str
    ALGORITHM: str
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    PINECONE_API_KEY: str
    PINECONE_ENVIRONMENT: str
    aws_access_key_id : str
    aws_secret_access_key: str
    

    # S3 compatible storage.
    AWS_ENDPOINT_URL_S3:str
    AWS_ACCESS_KEY_ID:str
    AWS_SECRET_ACCESS_KEY:str
    AWS_REGION:str
    NEON_BUCKET:str

    # --- Database Configuration ---
    # Automatically falls back to local if not provided (useful for AWS RDS later)
    DATABASE_URL: str

    LANGGRAPH_DB_URL:str

    # --- Redis Configuration ---

    REDIS_URL: str
    # --- File Paths (Dynamic for Local/Cloud compatibility) ---
    # This tells Pydantic where to find the .env file
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore" # Ignores extra variables in .env that aren't defined here
    )

# Create a singleton instance to be used across the app
settings = Settings()

# On HF Spaces: write JSON content to temp file
