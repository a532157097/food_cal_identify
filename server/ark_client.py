import base64
import json
import mimetypes
from pathlib import Path

import httpx

MOCK_NUTRITION = {
    "foods": [
        {
            "name": "白米饭",
            "weight_g": 200,
            "calories_kcal": 232,
            "protein_g": 5.2,
            "fat_g": 0.6,
            "carb_g": 51.6,
            "confidence": 0.92,
        },
        {
            "name": "清炒西兰花",
            "weight_g": 120,
            "calories_kcal": 42,
            "protein_g": 3.4,
            "fat_g": 1.2,
            "carb_g": 5.1,
            "confidence": 0.81,
        },
    ],
    "total_calories_kcal": 274,
    "summary": "这是一份米饭配西兰花，热量主要来自白米饭。",
    "tips": "示例数据：当前是模拟模式。配置火山方舟 API Key 和接入点后会返回真实识别结果。",
}

DEFAULT_SYSTEM_PROMPT = """你是食物营养识别专家，目标是尽量准确地估算热量。

估算步骤：
1. 先列出图里所有食物和饮料，正餐、菜肴、主食、饮料、水果、零食、包装食品都要识别；包装食品若能看到营养标签，优先按标签换算。
2. 借助餐盘、餐具、手等常见物体估算每份重量（克）；图片里已经被吃掉一部分时，按整份估算。
3. 参考中国食物成分表的每 100 克常见数值估算，并考虑烹饪方式：油炸、红烧、干锅、奶油、糖浆等热量远高于清蒸、水煮，要把额外加入的油、糖、酱汁算进去。
4. 用 蛋白质×4 + 碳水×4 + 脂肪×9 反算热量，和 calories 核对，两者偏差控制在 10% 以内，不一致时修正脂肪或碳水。
5. 同类食物合并为一项，重量相加。

只返回一个 JSON 数组，不要解释，不要用 markdown。每个对象都要有这 7 个字段：
food_name、weight、note、calories、protein、carb、fat。
note 不超过 12 个字（可写烹饪方式或分量依据）。数字不带单位。没有的营养素填 0。图片里没有食物或饮料时返回 []。

示例：
[{"food_name":"拿铁","weight":300,"note":"中杯含奶","calories":180,"protein":9,"carb":16,"fat":8}]"""


class ArkError(Exception):
    pass


def recognize(settings, path):
    last_error = None
    for attempt in range(4):
        try:
            return _recognize_once(settings, path)
        except (ArkError, httpx.HTTPError, OSError) as exc:
            last_error = exc
            if attempt == 3:
                raise
    raise last_error


def _recognize_once(settings, path):
    if settings["ark_mock"]:
        return {
            "code": 0,
            "data": json.dumps(MOCK_NUTRITION, ensure_ascii=False),
            "debug_url": "",
            "msg": "",
        }
    api_key = settings["ark_api_key"]
    model = settings["ark_model"]
    if not api_key or not model:
        raise ArkError(
            "还没有配置火山方舟。请在 server/.env 填写 ARK_API_KEY 和 ARK_MODEL，"
            "或临时把 ARK_MOCK 设为 1 查看示例结果"
        )
    client = ArkClient(settings)
    return client.recognize(path)


class ArkClient(object):
    def __init__(self, settings):
        self.base = settings["ark_api_base"]
        self.api_key = settings["ark_api_key"]
        self.model = settings["ark_model"]
        self.timeout = settings["ark_timeout"]
        self.system_prompt = settings["ark_system_prompt"] or DEFAULT_SYSTEM_PROMPT

    def recognize(self, path):
        image_url = _build_image_data_url(path)
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": self.system_prompt},
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": image_url}},
                    ],
                },
            ],
            "temperature": 0.2,
        }
        response = httpx.post(
            self.base + "/chat/completions",
            headers={
                "Authorization": "Bearer " + self.api_key,
                "Content-Type": "application/json",
            },
            json=body,
            timeout=self.timeout,
        )
        return self._parse_response(response)

    def _parse_response(self, response):
        try:
            body = response.json()
        except Exception:
            raise ArkError("火山方舟返回了无法解析的内容（HTTP %s）" % response.status_code)
        if response.status_code >= 400:
            error = body.get("error")
            if isinstance(error, dict):
                message = error.get("message") or error.get("msg")
            else:
                message = body.get("msg") or body.get("message")
            raise ArkError(message or ("火山方舟请求失败 HTTP %s" % response.status_code))
        try:
            content = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise ArkError("火山方舟没有返回识别内容")
        if isinstance(content, list):
            text_parts = []
            for part in content:
                if isinstance(part, dict) and part.get("type") == "text":
                    text_parts.append(part.get("text") or "")
            content = "".join(text_parts)
        return {
            "code": 0,
            "data": content,
            "debug_url": body.get("id") or "",
            "msg": "",
        }


def _build_image_data_url(path):
    image_path = Path(path)
    content_type = mimetypes.guess_type(image_path.name)[0] or "image/jpeg"
    data = image_path.read_bytes()
    encoded = base64.b64encode(data).decode("ascii")
    return "data:%s;base64,%s" % (content_type, encoded)
