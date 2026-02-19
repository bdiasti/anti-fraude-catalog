import os

from dotenv import load_dotenv
from pydantic import BaseModel

load_dotenv()


class Settings(BaseModel):
    azure_endpoint: str = os.getenv("AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT", "")
    azure_key: str = os.getenv("AZURE_DOCUMENT_INTELLIGENCE_KEY", "")


settings = Settings()
