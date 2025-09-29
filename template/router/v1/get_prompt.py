import requests
import json
import logging
from template.agent.prompts import CLASSIFICATION_PROMPT, DEFAULT_CLASSIFICATION_PROMPT, DEFAULT_SYSTEM_PROMPT, SYSTEM_PROMPT
from template.configs.environments import env

# Configure logging
logging.basicConfig(
    level=logging.INFO, 
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)

def get_list_chatbots() -> list:
    """Fetch the list of chatbots from an external API.

    Returns:
        list: A list of chatbots.
    """
    url = env.CHATBOTS_URL
    response = requests.get(url)
    
    if response.status_code == 200:
        return response.json()
    else:
        raise Exception(f"❌ Failed to fetch chatbots: {response.status_code} - {response.text}")

def get_prompt(channel_id: str, social_network_id: str) -> dict:
    """Fetch the prompt configuration for a given channel and social network.

    Args:
        channel_id (str): The ID of the channel.
        social_network_id (str): The ID of the social network.

    Returns:
        dict: A dictionary containing the prompt configuration.
    """

    logger.info(f"🏷️ Fetching prompt for channel_id: {channel_id}, social_network_id: {social_network_id}")

    list_chatbots = get_list_chatbots()

    for chatbot in list_chatbots:
        if chatbot.get("channelId") == channel_id and chatbot.get("socialNetworkId") == social_network_id:
            chatbot_id = chatbot.get("id")

            logger.info(f"🏷️ Fetching prompt configuration for chatbot ID: {chatbot_id}")

            url = env.CHATBOTS_INFO_URL.replace("<chatbot_id>", str(chatbot_id))
            response = requests.get(url)

            if response.status_code == 200:
                data = response.json()

                chatbot_info = data.get("chatbot")
                # Get full info
                system_prompt = chatbot_info.get("systemPrompt")
                name = chatbot_info.get("name")
                description = chatbot_info.get("description")
                response_length = chatbot_info.get("responseLength")
                temperature = chatbot_info.get("temperature")
                personality = chatbot_info.get("personality")
                language = chatbot_info.get("language")
                new_name = name.split(" ")[0]
                forbidden_words = chatbot_info.get("forbiddenWords")
                return {
                    "system_prompt": system_prompt,
                    "new_name": new_name,
                    "name": name,
                    "description": description,
                    "response_length": response_length,
                    "temperature": temperature,
                    "personality": personality,
                    "language": language,
                    "forbidden_words": forbidden_words,
                    "status": "success"
                }
        else:
            continue

    return {
        "status": "error", 
        "message": "Prompt configuration not found for the given channel and social network."
    }

def get_full_prompt(channel_id: str, social_network_id: str, changing_prompt: str, default_prompt: str) -> str:
    # Get prompt configuration
    prompt_data = get_prompt(channel_id, social_network_id)
    
    # If no valid prompt data, return default prompt
    if prompt_data in [None, {}, {"status": "error"}]:
        logger.error(f"No prompt configuration found for channel_id {channel_id} and social_network_id {social_network_id}. Using default prompt.")
        return default_prompt

    # Replace placeholders in the system prompt
    system_prompt = f"\nEm tên là {prompt_data.get('new_name', '')}\n" + prompt_data.get("system_prompt", default_prompt)
    prompt_configed = changing_prompt.replace("<<REPLACE_PROMPT>>", system_prompt if system_prompt else "")

    # Replace length output
    length_limit = prompt_data.get("response_length", None)
    prompt_length = length_limit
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

    # Replace language
    language = prompt_data.get("language", "Tiếng Việt")
    language_str = language + ".\n- Văn phong tự nhiên, lịch sự."
    prompt_language = language_str
    prompt_configed = prompt_configed.replace("<<LANGUAGE>>", prompt_language)
    logger.info(f'🏷️ Prompt with language:\n{prompt_language}')
    
    ### Add chatbot name
    name = prompt_data.get('new_name', 'Karofi')
    prompt_configed = prompt_configed.replace("<<CHATBOT_NAME>>", name)
    logger.info(f'🏷️ Prompt with chatbot name: {name}')

    ### Add description
    description = prompt_data.get("description", None)
    if description not in [None, ""]:
        prompt_configed = prompt_configed.replace("<<DESCRIPTION>>", description)
        logger.info(f'🏷️ Prompt with description: {description}')

    ### Add forbidden words
    forbidden_words = prompt_data.get("forbidden_words", None)
    if forbidden_words not in [None, ""]:
        header = "---\n\n### Các từ/kiểu cần tránh:\n"
        forbidden_words = header + "- Không dùng các từ/kiểu sau: " + forbidden_words + "."
    else:
        forbidden_words = ""
    prompt_configed = prompt_configed.replace("<<AVOID_WORDS>>", forbidden_words)
    logger.info(f'🏷️ Final prompt with forbidden words:\n{forbidden_words}')

    return {
        "prompt": prompt_configed,
        "temperature": float(prompt_data.get("temperature", 0.2)),
    }

if __name__ == "__main__":
    # Example usage
    try:
        # chatbots = get_list_chatbots()
        # print("List of Chatbots:", json.dumps(chatbots, indent=2))
        prompt = get_full_prompt("49037077-441d-455b-92d7-74046180048d", "crm_1")

        print("Prompt Configuration:")
        print(json.dumps(prompt, indent=2, ensure_ascii=False))

        print("Prompt Text:")
        print(prompt.get("prompt", "No prompt found"))

    except Exception as e:
        print(str(e))