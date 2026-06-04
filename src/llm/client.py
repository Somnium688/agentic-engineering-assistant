import os


def call_llm(prompt: str) -> str:
    """Call a DeepSeek model through the OpenAI-compatible API."""
    try:
        from dotenv import load_dotenv
        from openai import OpenAI
    except ImportError as exc:
        return f"LLM_ERROR: 缺少 LLM 依赖：{exc}。请先安装 requirements.txt。"

    load_dotenv()

    api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").strip()
    model = os.getenv("DEEPSEEK_MODEL", "deepseek-chat").strip()

    if not api_key or api_key == "your_api_key_here":
        return "LLM_ERROR: 未配置 DEEPSEEK_API_KEY，已跳过 LLM 调用。"

    try:
        client = OpenAI(api_key=api_key, base_url=base_url, timeout=30.0)
        response = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "你是一个严谨的工程排障助手。你必须只基于用户提供的项目上下文、"
                        "工具结果和分析依据回答，不允许编造未提供的文件内容或运行结果。"
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
        )
        content = response.choices[0].message.content
        if not content:
            return "LLM_ERROR: LLM 返回了空内容。"
        return content.strip()
    except Exception as exc:
        return f"LLM_ERROR: LLM 调用失败：{exc}"
