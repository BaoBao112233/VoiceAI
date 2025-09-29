import logging
import json
import os
from datetime import datetime
from fastapi import APIRouter, Depends, BackgroundTasks
from cachetools import TTLCache

from template.agent.agent import Agent
from template.configs.environments import env
from template.schemas.model import (
    ChatRequest, 
    ChatResponse, 
    ChatRequestAPI,
    ResponseFormatter,
    PromptSettingConfig,
    ChatBotSetting,
    APIResponse
)
from template.agent.prompts import CLASSIFICATION_PROMPT, DEFAULT_CLASSIFICATION_PROMPT, SYSTEM_PROMPT, DEFAULT_SYSTEM_PROMPT
from template.router.v1.get_prompt import get_full_prompt

# Configure logging
logging.basicConfig(
    level=logging.INFO, 
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)

AiRouter = APIRouter(
    prefix="/ai", tags=["Chat AI"]
)

Prompt_Router = APIRouter(
    prefix="/prompt", tags=["Prompt Management"]
)

cache = TTLCache(maxsize=500, ttl=300)


@AiRouter.post("/livechat", response_model=ChatResponse)
async def livechat(request: ChatRequestAPI, background_tasks: BackgroundTasks):
    """Process a chat message and return a response"""
    try:
        # Lấy prompt từ file JSON nếu có chatId
        prompt_data = get_full_prompt(request.channelId, request.socialNetworkId, SYSTEM_PROMPT, DEFAULT_SYSTEM_PROMPT)

        agent = Agent(
            prompt=prompt_data.get("prompt", DEFAULT_SYSTEM_PROMPT),
            temperature=prompt_data.get("temperature", 0.2),
            model=env.MODEL_NAME
        )

        # Convert to internal ChatRequest
        chat_request = ChatRequest(
            conversationId=request.conversationId,
            sessionId=request.sessionId,
            message=request.message,
            channelId=request.channelId,
            socialNetworkId=request.socialNetworkId,
            pageName=request.pageName
        )

        logger.info(f'⚙️  sessionId: {request.sessionId} | channelId: {request.channelId} | socialNetworkId: {request.socialNetworkId} | message: {request.message} | pageName: {request.pageName}')

        # Process the request
        response = agent.chat(chat_request)
        
        return response
    except Exception as e:
        logger.error(f"Error processing chat request: {str(e)}", exc_info=True)
        return ChatResponse(
            sessionId=request.sessionId,
            response=ResponseFormatter(
                message="Xin lỗi, đã có lỗi xảy ra khi xử lý yêu cầu của bạn. Vui lòng thử lại.",
                code="General",
                notifi="Xin lỗi, đã có lỗi xảy ra khi xử lý yêu cầu của bạn. Vui lòng thử lại.",
                voc_id="",
                status="error"
            ),
            error_status="error"
        )


@AiRouter.post("/digitalchat", response_model=ChatResponse)
async def digitalchat(request: ChatRequestAPI, background_tasks: BackgroundTasks):
    """Process a chat message and return a response"""
    try:
        # Lấy prompt từ file JSON nếu có chatId
        prompt_data = get_full_prompt(request.channelId, request.socialNetworkId, CLASSIFICATION_PROMPT, DEFAULT_CLASSIFICATION_PROMPT)

        agent = Agent(
            prompt=prompt_data.get("prompt", DEFAULT_CLASSIFICATION_PROMPT),
            temperature=prompt_data.get("temperature", 0.2),
            # temperature=0.2,
            model=env.MODEL_NAME
        )

        # Convert to internal ChatRequest
        chat_request = ChatRequest(
            conversationId=request.conversationId,
            sessionId=request.sessionId,
            message=request.message if request.message not in [None, ""] else ".",
            channelId=request.channelId,
            socialNetworkId=request.socialNetworkId,
            pageName=request.pageName
        )

        logger.info(f'⚙️  sessionId: {request.sessionId} | channelId: {request.channelId} | socialNetworkId: {request.socialNetworkId} | message: {request.message} | pageName: {request.pageName}')

        # Process the request
        response = agent.chat(chat_request)
        
        return response
    except Exception as e:
        logger.error(f"Error processing chat request: {str(e)}", exc_info=True)
        return ChatResponse(
            sessionId=request.sessionId,
            response=ResponseFormatter(
                message="Xin lỗi, đã có lỗi xảy ra khi xử lý yêu cầu của bạn. Vui lòng thử lại.",
                code="General",
                notifi="Xin lỗi, đã có lỗi xảy ra khi xử lý yêu cầu của bạn. Vui lòng thử lại.",
                voc_id="",
                status="error"
            ),
            error_status="error"
        )


@Prompt_Router.post("/prompt-setting", response_model=APIResponse)
async def prompt_setting(
    request: ChatBotSetting,
    background_tasks: BackgroundTasks):
    try:

        # Add user-defined prompt into system prompt
        logger.info(f'User defined prompt:\n{request.systemPrompt}')
        prompt_configed = SYSTEM_PROMPT.replace("<<REPLACE_PROMPT>>", request.systemPrompt if request.systemPrompt else "")

        # Add style if provided
        prompt_style = f"""
---

### Phong cách trả lời: 
- Luôn xưng hô theo cách khách hàng đã dùng. Nếu không rõ, mặc định "anh/chị".
- Luôn đặt khách hàng ở trung tâm, tuyệt đối không phán đoán hay nêu ý kiến cá nhân.
"""
        style_str = ""
        if style_str not in [None, ""]:
            prompt_style = prompt_style + "- Văn phong " + style_str + ", đồng cảm với vấn đề khách hàng"
        else:
            prompt_style = prompt_style + "- Đồng cảm với vấn đề khách hàng"

        logger.info(f'Prompt style:\n{prompt_style}')

        prompt_configed = prompt_configed.replace("<<STYPE_REPLACE>>", prompt_style)

        # Add Length limit
        prompt_length = request.length_limit
        if prompt_length not in [None, ""]:
            if prompt_length.lower() in ["ngắn", "ngan"]:
                prompt_length = "Ngắn gọn, trực tiếp, đúng trọng tâm.\n- Không lan man hoặc thêm thông tin ngoài phạm vi."
            elif prompt_length.lower() in ["vừa", "vua", "trung bình"]:
                prompt_length = "Vừa phải, đủ ý, không quá dài, không quá ngắn.\n- Không lan man hoặc thêm thông tin ngoài phạm vi."
            elif prompt_length.lower() in ["dài", "dai"]:
                prompt_length = "Chi tiết, đầy đủ, giải thích rõ ràng.\n- Không lan man hoặc thêm thông tin ngoài phạm vi."
            header = "---\n\n### Độ dài phản hồi:\n"
            prompt_length = header + "- " + prompt_length
        else:
            prompt_length = ""
        prompt_configed = prompt_configed.replace("<<LENGTH_REPLACE>>", prompt_length)

        logger.info(f'🏷️ Prompt with length:\n{prompt_length}')

        ### Add laguage
        header = "---\n\n### Ngôn ngữ phản hồi:\n"
        language_str = "- " + request.language + ".\n- Văn phong tự nhiên, lịch sự."
        prompt_language = header + language_str
        prompt_configed = prompt_configed.replace("<<LANGUAGE_REPLACE>>", prompt_language)

        logger.info(f'🏷️ Prompt with language:\n{prompt_language}')

        ### Add forbidden words
        forbidden_words = request.forbiddenWords
        if forbidden_words not in [None, ""]:
            header = "---\n\n### Các từ/kiểu cần tránh:\n"
            forbidden_words = header + "- Không dùng các từ/kiểu sau: " + forbidden_words + "."
        else:
            forbidden_words = ""
        prompt_configed = prompt_configed.replace("<<AVOID_REPLACE>>", forbidden_words)

        logger.info(f'🏷️ Final prompt with forbidden words:\n{forbidden_words}')
        
        # Convert to internal PromptSettingConfig
        prompt_setting = PromptSettingConfig(
            name=request.name,
            description=request.description,
            session_id=request.sessionId,
            temperature=request.temperature,
            prompt=prompt_configed
        )

        # Save to JSON file
        try:
            os.makedirs("saved_prompt", exist_ok=True)

            # Path to the main prompt_setting.json file
            filepath = os.path.join("saved_prompt", "prompt_setting.json")
            
            # Load existing data or create empty dict
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    all_prompts = json.load(f)
            except (FileNotFoundError, json.JSONDecodeError):
                all_prompts = {}
            
            # Check if chat_id already exists
            chat_id_str = str(request.chat_id)
            is_update = chat_id_str in all_prompts
            
            # Convert to dict and add timestamp
            prompt_data = prompt_setting.model_dump()
            prompt_data["created_at"] = datetime.now().isoformat()
            
            # Add or update the prompt for this chat_id
            all_prompts[chat_id_str] = prompt_data
            
            # Save back to file
            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(all_prompts, f, ensure_ascii=False, indent=2)
            
            action = "cập nhật" if is_update else "tạo mới"
            logger.info(f"Prompt setting {action} for chat_id {request.chat_id} to: {filepath}")
            
        except Exception as save_error:
            logger.error(f"Error saving prompt to file: {str(save_error)}")
            # Continue execution even if saving fails

        # Process the request
        success_message = f"Cài đặt prompt thành công! Đã {'cập nhật' if is_update else 'tạo mới'} cho chat_id {request.chat_id}."

        return APIResponse(
            response=success_message,
            error_status="success"
        )
    except Exception as e:
        logger.error(f"Error processing prompt setting request: {str(e)}", exc_info=True)
        return APIResponse(
            response="Có lỗi xảy ra khi cài đặt prompt.",
            error_status="error"
        )

'''
@AiRouter.get("/prompt-settings", response_model=ChatResponse)
async def get_prompt_settings():
    """Get list of all saved prompt settings"""
    try:
        filepath = os.path.join("saved_prompt", "prompt_setting.json")
        
        if not os.path.exists(filepath):
            return ChatResponse(
                response=ResponseFormatter(
                    message="Chưa có prompt nào được lưu.",
                    code="General"
                ),
                error_status="success"
            )
        
        with open(filepath, "r", encoding="utf-8") as f:
            all_prompts = json.load(f)
        
        # Return summary of all prompts
        prompt_list = []
        for chat_id, prompt_data in all_prompts.items():
            prompt_list.append({
                "chat_id": prompt_data.get("chat_id"),
                "name": prompt_data.get("name"),
                "description": prompt_data.get("description"),
                "created_at": prompt_data.get("created_at")
            })
        
        return ChatResponse(
            response=ResponseFormatter(
                message=f"Có {len(prompt_list)} prompt đã được lưu. Chi tiết: {json.dumps(prompt_list, ensure_ascii=False)}",
                code="General"
            ),
            error_status="success"
        )
        
    except Exception as e:
        logger.error(f"Error getting prompt settings: {str(e)}", exc_info=True)
        return ChatResponse(
            response=ResponseFormatter(
                message="Lỗi khi lấy danh sách prompt.",
                code="General"
            ),
            error_status="error"
        )


@AiRouter.get("/prompt-setting/{chat_id}", response_model=APIResponse)
async def get_prompt_setting(chat_id: int):
    """Get specific prompt setting by chat_id"""
    try:
        prompt_data = get_prompt_by_chat_id(chat_id)
        
        if prompt_data is None:
            return APIResponse(
                response=f"Không tìm thấy prompt cho chat_id {chat_id}.",
                error_status="not_found"
            )
        
        # Trả về thông tin prompt dưới dạng JSON string
        return APIResponse(
            response=json.dumps(prompt_data, ensure_ascii=False, indent=2),
            error_status="success"
        )
        
    except FileNotFoundError:
        return APIResponse(
            response="File prompt_setting.json chưa được tạo.",
            error_status="file_not_found"
        )
    except json.JSONDecodeError:
        return APIResponse(
            response="Lỗi định dạng file JSON.",
            error_status="json_error"
        )
    except Exception as e:
        logger.error(f"Error getting prompt setting for chat_id {chat_id}: {str(e)}", exc_info=True)
        return APIResponse(
            response=f"Lỗi khi lấy prompt cho chat_id {chat_id}.",
            error_status="error"
        )


@AiRouter.get("/prompt-content/{chat_id}", response_model=APIResponse)
async def get_prompt_content(chat_id: int):
    """Get only the prompt content (string) for a specific chat_id"""
    try:
        prompt_data = get_prompt_by_chat_id(chat_id)
        
        if prompt_data is None:
            return APIResponse(
                response=f"Không tìm thấy prompt cho chat_id {chat_id}.",
                error_status="not_found"
            )
        
        # Chỉ trả về nội dung prompt
        prompt_content = prompt_data.get("prompt", "")
        return APIResponse(
            response=prompt_content,
            error_status="success"
        )
        
    except Exception as e:
        logger.error(f"Error getting prompt content for chat_id {chat_id}: {str(e)}", exc_info=True)
        return APIResponse(
            response=f"Lỗi khi lấy nội dung prompt cho chat_id {chat_id}.",
            error_status="error"
        )


@AiRouter.get("/prompt-info/{chat_id}", response_model=APIResponse) 
async def get_prompt_info(chat_id: int):
    """Get prompt info (without full prompt content) for a specific chat_id"""
    try:
        prompt_data = get_prompt_by_chat_id(chat_id)
        
        if prompt_data is None:
            return APIResponse(
                response=f"Không tìm thấy prompt cho chat_id {chat_id}.",
                error_status="not_found"
            )
        
        # Trả về thông tin cơ bản (không bao gồm prompt content)
        info = {
            "chat_id": prompt_data.get("chat_id"),
            "name": prompt_data.get("name"),
            "description": prompt_data.get("description"),
            "temperature": prompt_data.get("temperature"),
            "created_at": prompt_data.get("created_at"),
            "user_id": prompt_data.get("user_id"),
            "session_id": prompt_data.get("session_id")
        }
        
        return APIResponse(
            response=json.dumps(info, ensure_ascii=False, indent=2),
            error_status="success"
        )
        
    except Exception as e:
        logger.error(f"Error getting prompt info for chat_id {chat_id}: {str(e)}", exc_info=True)
        return APIResponse(
            response=f"Lỗi khi lấy thông tin prompt cho chat_id {chat_id}.",
            error_status="error"
        )
'''