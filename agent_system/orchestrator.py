"""
Orchestrator — Não chỉ huy điều phối sub-agents.
 
Triết lý từ bài viết:
  - Routing thông minh: không phải lúc nào cũng cần cả 3 agents
  - Pass kết quả EXPLICITLY giữa agents (không share context tự động)
  - Mỗi agent chạy xong → kết quả được summarize → pass vào agent tiếp theo
"""
 
import os
from agents.base_agent import SubAgent
from agents.definitions import create_agent_definitions
from agents.tools import TOOL_REGISTRY
 
# ─── ROUTING LOGIC ───────────────────────────────────────────────────────────
 
def route_task(user_input: str) -> str:
    """
    Phân tích task và quyết định pipeline nào phù hợp.
    
    Thay vì luôn chạy full pipeline (explore → design → code),
    chỉ chạy những bước thực sự cần thiết.
    
    Returns: "explore_only" | "design_only" | "code_only" | "full_pipeline"
    """
    input_lower = user_input.lower()
 
    # Task chỉ cần khám phá
    explore_keywords = ["phân tích", "xem cấu trúc", "tìm hiểu", "giải thích", "mô tả", "quét"]
    if any(k in input_lower for k in explore_keywords):
        # Nếu không có từ khóa viết code → chỉ explore
        code_keywords = ["tạo", "viết", "thêm", "implement", "sửa", "fix", "build"]
        if not any(k in input_lower for k in code_keywords):
            return "explore_only"
 
    # Task đơn giản — đã rõ ràng, không cần explore
    simple_code_patterns = [
        "sửa lỗi", "fix bug", "đổi tên", "rename", "xóa dòng",
        "thêm comment", "format code"
    ]
    if any(k in input_lower for k in simple_code_patterns):
        return "code_only"  # Coder đủ thông minh để tự đọc file nếu cần
 
    # Mặc định: full pipeline cho task phức tạp
    return "full_pipeline"
 
 
# ─── ORCHESTRATOR CLASS ──────────────────────────────────────────────────────
 
class AgentOrchestrator:
    """
    Điều phối các sub-agents theo pipeline phù hợp.
    Không inject context tự động — pass explicitly như Claude Code làm.
    """
 
    def __init__(self, project_path: str, llm_configs: dict):
        self.project_path = project_path
 
        # Tạo agent definitions
        agent_defs = create_agent_definitions(project_path, llm_configs)
 
        # Khởi tạo sub-agents với tool restrictions
        self.agents = {
            name: SubAgent(definition=defn, tool_registry=TOOL_REGISTRY)
            for name, defn in agent_defs.items()
        }
 
        print(f"\n✅ Orchestrator khởi tạo thành công")
        print(f"   📂 Project: {project_path}")
        print(f"   🤖 Agents: {', '.join(self.agents.keys())}")
        print(f"   🔧 Tool restrictions:")
        for name, agent in self.agents.items():
            tools = list(agent.tools.keys()) or ["(none)"]
            print(f"      [{name}]: {', '.join(tools)}")
 
    def run(self, user_input: str) -> str:
        """Entry point chính — route và chạy task"""
        pipeline = route_task(user_input)
 
        print(f"\n🧭 Pipeline được chọn: [{pipeline.upper()}]")
        print(f"   Task: {user_input[:80]}{'...' if len(user_input) > 80 else ''}")
 
        if pipeline == "explore_only":
            return self._run_explore_only(user_input)
        elif pipeline == "code_only":
            return self._run_code_only(user_input)
        else:
            return self._run_full_pipeline(user_input)
 
    # ─── PIPELINES ──────────────────────────────────────────────────────────
 
    def _run_explore_only(self, user_input: str) -> str:
        """Chỉ chạy explorer"""
        print("\n▶ Bước 1/1: Explorer")
        return self.agents["explorer"].run(
            task=f"Phân tích project tại {self.project_path}. Yêu cầu: {user_input}"
        )
 
    def _run_code_only(self, user_input: str) -> str:
        """Chỉ chạy coder — task đơn giản, không cần explore/design"""
        print("\n▶ Bước 1/1: Coder")
        return self.agents["coder"].run(
            task=f"Thực hiện thay đổi sau trong project {self.project_path}: {user_input}"
        )
 
    def _run_full_pipeline(self, user_input: str) -> str:
        """Full pipeline: Explorer → Architect → Coder"""
 
        # ── BƯỚC 1: Explorer khám phá codebase ──────────────────────────────
        print("\n▶ Bước 1/3: Explorer — Phân tích codebase")
        explore_result = self.agents["explorer"].run(
            task=(
                f"Phân tích project tại {self.project_path} để chuẩn bị implement:\n"
                f"'{user_input}'\n\n"
                f"Cần biết: cấu trúc folder, conventions, và vị trí chính xác để thêm code."
            )
        )
 
        # ── BƯỚC 2: Architect thiết kế (nhận kết quả từ Explorer) ───────────
        print("\n▶ Bước 2/3: Architect — Thiết kế giải pháp")
        design_result = self.agents["architect"].run(
            task=(
                f"Thiết kế giải pháp kỹ thuật để implement:\n'{user_input}'"
            ),
            # Pass kết quả explore EXPLICITLY — không share context tự động
            input_context=f"BÁO CÁO CẤU TRÚC TỪ EXPLORER:\n{explore_result}"
        )
 
        # ── BƯỚC 3: Coder implement (nhận kết quả từ Architect) ─────────────
        print("\n▶ Bước 3/3: Coder — Implement")
        code_result = self.agents["coder"].run(
            task=(
                f"Implement theo bản thiết kế sau. Yêu cầu gốc: '{user_input}'"
            ),
            # Pass thiết kế EXPLICITLY — coder không biết gì về explore step
            input_context=f"BẢN THIẾT KẾ TỪ ARCHITECT:\n{design_result}"
        )
 
        # ── TÓM TẮT KẾT QUẢ ─────────────────────────────────────────────────
        summary = (
            f"\n{'='*60}\n"
            f"📋 TỔNG KẾT\n"
            f"{'='*60}\n"
            f"Task: {user_input}\n\n"
            f"[EXPLORER]\n{explore_result[:300]}...\n\n"
            f"[ARCHITECT]\n{design_result[:300]}...\n\n"
            f"[CODER — KẾT QUẢ CUỐI]\n{code_result}\n"
        )
        return summary
