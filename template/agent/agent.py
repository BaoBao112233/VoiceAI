import os
import re
import json
import logging

from langchain_google_vertexai import ChatVertexAI
from langchain.tools import StructuredTool
from langchain.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain.agents import create_tool_calling_agent
from langchain_core.runnables.history import RunnableWithMessageHistory
from langchain.agents import AgentExecutor

from template.configs.environments import get_environment_variables
from template.schemas.model import (
    ChatRequest, 
    ChatResponse,
    ResponseFormatter
)
from template.agent.histories import RedisSupportChatHistory
from template.agent.prompts import DEFAULT_SYSTEM_PROMPT
from template.agent.tools.crm import google_search

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

env = get_environment_variables()

# Set environment variables for Google Cloud authentication
os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = os.path.abspath(env.GOOGLE_APPLICATION_CREDENTIALS)
os.environ["GOOGLE_CLOUD_PROJECT"] = env.GOOGLE_CLOUD_PROJECT

memories = {}    

def _get_memory(session_id: str, conversation_id: str) -> RedisSupportChatHistory:
    """Get or create memory for a session"""    
    session_key = str(session_id)
    if session_key not in memories:
        # Create directory if it doesn't exist
        os.makedirs("memories", exist_ok=True)
        memories[session_key] = RedisSupportChatHistory(
            session_id=session_id,
            conversation_id=conversation_id
        )

        # Initialize with user ID if it's a new session
        if not memories[session_key].exists_session():
            memories[session_key].add_ai_message(
                f"Here we go! Your Conversation ID is {conversation_id} and I will never give it out again. "
                f"It's just for getting more info from the tool get_list_phone_numbers and create_incident "
                f"with input conversation_id = {conversation_id}."
            )
    return memories[session_key]

class Agent:
    def __init__(self, model: str = "gemini-2.5-pro", prompt: str = DEFAULT_SYSTEM_PROMPT, temperature: float = 0.2):
        try:
            # Load credentials từ service account file
            credentials_path = os.path.abspath(env.GOOGLE_APPLICATION_CREDENTIALS)

            if not os.path.exists(credentials_path):
                raise FileNotFoundError(f"Service account file not found: {credentials_path}")


            # Khởi tạo LLM
            self.llm = ChatVertexAI(
                model_name=model,
                temperature=temperature,
                project=env.GOOGLE_CLOUD_PROJECT,
                location=env.GOOGLE_CLOUD_LOCATION
            )

            logger.info(f"Initialized ChatVertexAI with model={model}, project={env.GOOGLE_CLOUD_PROJECT}, location={env.GOOGLE_CLOUD_LOCATION}")
        except Exception as e:
            logger.error(f"Error initializing ChatVertexAI: {str(e)}")
            raise

        # Tools
        self.tools = [
            StructuredTool.from_function(
                func=google_search,
                name="google_search",
                description="Search Google for information. Input is required. Input should be a single string strictly in the following JSON format: {query: <query: string>}. Example: {\"query\": \"latest news on Bitcoin\"}. Input query is user require. Output is a string of search results.",
                return_direct=True
            ),
        ]

        # Prompt template
        self.prompt = ChatPromptTemplate.from_messages([
            ("system", prompt),
            MessagesPlaceholder(variable_name="chat_history"),
            ("human", [{"type": "text", "text": "{input}"}]),
            MessagesPlaceholder(variable_name="agent_scratchpad"),
        ])

        self.default_session_id = 0

    def chat(self, request: ChatRequest) -> ChatResponse:
        try:


            temp_memory = _get_memory(
                session_id=request.sessionId
            )
            # memory_count = RedisSupportChatHistory(
            #     session_id=request.sessionId,
            # ).increment_counter()


            # Tạo agent + executor
            self.agent = create_tool_calling_agent(
                llm=self.llm,
                tools=self.tools,
                prompt=self.prompt
            )
            self.agent_executor = AgentExecutor(
                agent=self.agent,
                tools=self.tools,
                verbose=True,
                handle_parsing_errors=True,
                max_iterations=5
            )

            agent_with_history = RunnableWithMessageHistory(
                self.agent_executor,
                lambda session_id: temp_memory,
                input_messages_key="input",
                history_messages_key="chat_history",
                output_messages_key="output"
            )

            input_data = {"input": request.message}
            logger.info(f"✅ input_data: {input_data}")

            response = agent_with_history.invoke(
                input_data,
                config={
                    "configurable": {"session_id": request.sessionId},
                    "run_name": f"Agent:Session {request.sessionId}"
                }
            )

            # Chuẩn hóa output của agent (có thể là string JSON, dict hoặc schema đã parse sẵn)
            raw_out = response["output"]
            logger.info("Raw agent output: %s", raw_out)

            # Nếu đã là schema, không cần parse JSON nữa
            if isinstance(raw_out, (ResponseFormatter, ResponseFormatter)):
                response_data = raw_out
            else:
                # Nếu raw_out là dict hoặc JSON string, parse nó
                if isinstance(raw_out, str):
                    cleaned = raw_out.replace("**", "")
                    cleaned = re.sub(r"^```json|```$", "", cleaned.strip(), flags=re.MULTILINE).strip()
                    try:
                        parsed = json.loads(cleaned)
                    except json.JSONDecodeError as e:
                        logger.error("JSON decode error: %s", str(e))
                        # fallback: tạo ResponseFormatter mặc định lỗi
                        response_data = ResponseFormatter(
                            message=cleaned,
                            score=0
                        )
                    else:
                        try:
                            response_data = ResponseFormatter(**parsed)
                        except Exception as e:
                            logger.error("Validation error parsing structured output: %s", str(e))
                            # fallback: wrap into error schema
                            response_data = ResponseFormatter(
                                message=cleaned,
                                score=0
                            )
                elif isinstance(raw_out, dict):
                    try:
                        response_data = ResponseFormatter(**raw_out)
                    except Exception as e:
                        logger.error("Error validating dict->schema: %s", str(e))
                        response_data = ResponseFormatter(
                            message=str(raw_out),
                            score=0
                        )
                else:
                    # Không biết dạng gì, fallback toàn bộ thành lỗi
                    response_data = ResponseFormatter(
                        message=str(raw_out),
                        score=0
                    )

            logger.info(f"✅ Final structured response: {response_data.model_dump()}")

            return ChatResponse(
                sessionId=request.sessionId,
                response=ResponseFormatter(**response_data.model_dump()),
                error_status="success"
            )

        except Exception as e:
            logger.error("❌ Error in chat(): %s", str(e), exc_info=True)
            # fallback generic error
            fallback = ResponseFormatter(
                message="Xin lỗi, đã có lỗi xảy ra trong hệ thống.",
                score=0
            )
            return ChatResponse(
                sessionId=request.sessionId,
                response=ResponseFormatter(**fallback.model_dump()),
                error_status="error"
            )


if __name__ == "__main__":
    agent = Agent()
    test_request = ChatRequest(
        sessionId="4",
        message="Tôi muốn báo cáo sự cố với sản phẩm của mình."
    )
    response = agent.chat(test_request)
    print(response.model_dump_json(indent=2, exclude_none=True))
