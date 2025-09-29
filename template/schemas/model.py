from typing import Optional
from typing import Any
from pydantic import BaseModel, Field

class ResponseFormatter(BaseModel):
    score: int = Field(..., description="Confidence score of the response")
    message: str = Field(..., description="The reasoned response message")

class ChatRequest(BaseModel):
    # conversationId: str
    sessionId: str
    message: str
    # channelId: str
    # socialNetworkId: str
    # pageName: Optional[str] = None

class ChatResponse(BaseModel):
    sessionId: str
    response: ResponseFormatter
    error_status: str = "success"

# Request models
class ChatRequestAPI(BaseModel):
    # conversationId: str = Field(..., description="Unique identifier for the conversation")
    sessionId: str = Field(..., description="Unique identifier for the user session")
    message: str = Field(..., description="User message to process")
    # channelId: str = Field(..., description="Unique identifier for the channel")
    # socialNetworkId: str = Field(..., description="Unique identifier for the social network")
    # pageName: Optional[str] = Field(None, description="Name of the page (if applicable)")

# Response models
class APIResponse(BaseModel):
    response: str
    error_status: str = "success"

