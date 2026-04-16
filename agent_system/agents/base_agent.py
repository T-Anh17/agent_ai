"""
Base Sub-agent: Mỗi agent = isolated context window + restricted tools + precise system prompt
Triết lý từ Claude Code Sub-agents:
  - Mỗi agent chỉ biết task của mình (không share context với agent khác)
  - Tool access bị restrict nghiêm ngặt
  - System prompt cụ thể, action-oriented
"""
import os
import json
import requests
from typing import Optional
from dataclasses import dataclass, field


@dataclass
class AgentDefinition:
    """
    Blueprint cho 1 sub-agent — tương đương file .md trong .claude/agents/
    """
    name: str
    description: str          # Dùng để ROUTING — phải action-oriented, có trigger keywords
    system_prompt: str        # Hướng dẫn cụ thể cho agent này
    allowed_tools: list[str]  # Chỉ các tool này được phép gọi
    llm_config: dict          # model, base_url, api_key, temperature
    max_iterations: int = 5


class SubAgent:
    """
    Mỗi SubAgent instance = 1 isolated context window.
    Không share state với agent khác — giống đúng Claude Code sub-agent.
    """

    def __init__(self, definition: AgentDefinition, tool_registry: dict):
        self.definition = definition
        # Chỉ inject tool nào được phép — đây là tool restriction
        self.tools = {
            name: fn
            for name, fn in tool_registry.items()
            if name in definition.allowed_tools
        }
        # Context window RIÊNG — reset mỗi lần agent được gọi
        self._context: list[dict] = []

    def run(self, task: str, input_context: Optional[str] = None) -> str:
        """
        Chạy agent với isolated context.
        input_context: kết quả từ agent trước (pass explicitly, không share tự động)
        """
        # Reset context window — mỗi lần gọi là 1 session độc lập
        self._context = []

        # Build user message
        user_message = task
        if input_context:
            user_message = f"Context từ bước trước:\n{input_context}\n\n---\nTask của bạn:\n{task}"

        self._context.append({"role": "user", "content": user_message})

        print(f"\n{'='*60}")
        print(f"🤖 [{self.definition.name.upper()}] Bắt đầu...")
        print(f"{'='*60}")

        # Agentic loop — agent tự quyết định khi nào dùng tool
        for iteration in range(self.definition.max_iterations):
            response = self._call_llm_with_tools()

            if response["stop_reason"] == "end_turn":
                # Agent đã xong — trả về kết quả
                result = response["content"]
                print(f"✅ [{self.definition.name}] Hoàn thành sau {iteration + 1} vòng")
                return result

            elif response["stop_reason"] == "tool_use":
                # Agent muốn dùng tool — thực thi và feed kết quả lại
                tool_results = self._execute_tools(response["tool_calls"])
                # Thêm vào context của agent này (vẫn isolated với agent khác)
                self._context.append({"role": "assistant", "content": response["raw_content"]})
                self._context.append({"role": "user", "content": tool_results})

        return "⚠️ Đã đạt giới hạn iterations."

    def _call_llm_with_tools(self) -> dict:
        """Gọi LLM API với tool definitions"""
        cfg = self.definition.llm_config

        provider = self.definition.llm_config.get("provider", "anthropic")
        if provider == "gemini":
            return self._call_gemini_with_tools()

        # Build tool schemas cho LLM
        tool_schemas = [
            self.tools[name]["schema"]
            for name in self.tools
        ]

        base_url = cfg['base_url'].rstrip('/')
        if base_url.endswith('/v1'):
            endpoint = f"{base_url}/messages"
        else:
            endpoint = f"{base_url}/v1/messages"

        actual_model = cfg['model']
        if actual_model.startswith('openai/'):
            actual_model = actual_model.replace('openai/', '')

        payload = {
            "model": actual_model,
            "max_tokens": 4096,
            "system": self.definition.system_prompt,
            "messages": self._context,
        }
        if tool_schemas:
            payload["tools"] = tool_schemas

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {cfg['api_key']}",
            "anthropic-version": "2023-06-01"
        }

        response = requests.post(
            endpoint,
            headers=headers,
            json=payload,
            timeout=120
        )
        response.raise_for_status()
        data = response.json()

        stop_reason = data.get("stop_reason", "end_turn")
        content_blocks = data.get("content", [])

        text_parts = []
        tool_calls = []
        for block in content_blocks:
            if block["type"] == "text":
                text_parts.append(block["text"])
            elif block["type"] == "tool_use":
                tool_calls.append(block)
                # Save mapping for Gemini compatibility if needed later
                if not hasattr(self, "_tool_id_map"): self._tool_id_map = {}
                self._tool_id_map[block["id"]] = block["name"]

        return {
            "stop_reason": stop_reason,
            "content": "\n".join(text_parts),
            "raw_content": content_blocks,
            "tool_calls": tool_calls,
        }

    def _call_gemini_with_tools(self) -> dict:
        """Adapter cho format của Google Gemini"""
        cfg = self.definition.llm_config
        
        # 1. Build Gemini Tools
        gemini_tools = None
        if self.tools:
            funcs = []
            for name, tool_data in self.tools.items():
                anthropic_schema = tool_data["schema"]["input_schema"]
                funcs.append({
                    "name": name,
                    "description": tool_data["schema"]["description"],
                    "parameters": anthropic_schema
                })
            gemini_tools = [{"functionDeclarations": funcs}]

        # 2. Map Context từ chuẩn nội bộ (giống Anthropic) sang chuẩn Gemini
        if not hasattr(self, "_tool_id_map"): self._tool_id_map = {}
        gemini_contents = []
        
        for msg in self._context:
            role = "user" if msg["role"] == "user" else "model"
            parts = []
            
            if isinstance(msg["content"], list):
                # Parse nội dung list (thường là raw_content từ assistant hoặc tool result từ user)
                for block in msg["content"]:
                    if block["type"] == "tool_use":
                        parts.append({
                            "functionCall": {
                                "name": block["name"],
                                "args": block["input"]
                            }
                        })
                        self._tool_id_map[block["id"]] = block["name"]
                    elif block["type"] == "tool_result":
                        tool_name = self._tool_id_map.get(block["tool_use_id"], "unknown_tool")
                        parts.append({
                            "functionResponse": {
                                "name": tool_name,
                                "response": {"result": block["content"]}
                            }
                        })
                    elif block["type"] == "text":
                        parts.append({"text": block["text"]})
            else:
                parts.append({"text": msg["content"]})
                
            if parts:
                gemini_contents.append({"role": role, "parts": parts})

        # 3. Request logic
        payload = {
            "contents": gemini_contents,
            "systemInstruction": {"parts": [{"text": self.definition.system_prompt}]}
        }
        if gemini_tools:
            payload["tools"] = gemini_tools

        import urllib.parse
        model_name = cfg["model"]
        api_key = cfg["api_key"]
        
        # Endpoint Gemini
        endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
        
        headers = {"Content-Type": "application/json"}
        response = requests.post(endpoint, headers=headers, json=payload, timeout=120)
        
        if not response.ok:
            raise Exception(f"Gemini API Error: {response.text}")
            
        data = response.json()
        
        # 4. Parse Gemini Response về chuẩn nội bộ
        candidates = data.get("candidates", [])
        if not candidates:
            return {"stop_reason": "end_turn", "content": "No response from Gemini", "raw_content": [], "tool_calls": []}
            
        parts = candidates[0].get("content", {}).get("parts", [])
        
        text_parts = []
        tool_calls = []
        raw_content = []
        
        import uuid
        for p in parts:
            if "text" in p:
                text_parts.append(p["text"])
                raw_content.append({"type": "text", "text": p["text"]})
            elif "functionCall" in p:
                call_id = f"call_{uuid.uuid4().hex[:8]}"
                name = p["functionCall"]["name"]
                args = p["functionCall"].get("args", {})
                
                tool_call_obj = {
                    "type": "tool_use",
                    "id": call_id,
                    "name": name,
                    "input": args
                }
                tool_calls.append(tool_call_obj)
                raw_content.append(tool_call_obj)
                self._tool_id_map[call_id] = name
                
        # Trong Gemini, kết thúc bình thường là 'STOP' (tương đương end_turn)
        # Nếu có function call, stop_reason hoặc candidates..finishReason không phải là tool_use như Anthropic
        # Nên mình tự deduce
        stop_reason = "tool_use" if tool_calls else "end_turn"

        return {
            "stop_reason": stop_reason,
            "content": "\n".join(text_parts),
            "raw_content": raw_content,
            "tool_calls": tool_calls,
        }

    def _execute_tools(self, tool_calls: list) -> list[dict]:
        """Thực thi tool calls — chỉ tool nào trong allowed_tools mới chạy được"""
        results = []
        for call in tool_calls:
            tool_name = call["name"]
            tool_input = call["input"]
            tool_use_id = call["id"]

            print(f"  🔧 [{self.definition.name}] Gọi tool: {tool_name}")

            if tool_name not in self.tools:
                # Tool bị restrict — trả về lỗi thay vì crash
                result_content = f"❌ Tool '{tool_name}' không được phép với agent '{self.definition.name}'"
                print(f"  🚫 Tool bị chặn: {tool_name}")
            else:
                try:
                    fn = self.tools[tool_name]["fn"]
                    result_content = fn(**tool_input)
                    print(f"  ✅ Tool {tool_name} thành công")
                except Exception as e:
                    result_content = f"Lỗi khi chạy {tool_name}: {str(e)}"

            results.append({
                "type": "tool_result",
                "tool_use_id": tool_use_id,
                "content": str(result_content)
            })

        return results