"""
AI Commander — Multi-Project Sub-agent System
Bám sát triết lý Claude Code Sub-agents:
  ✅ Isolated context window per agent
  ✅ Tool restriction per agent
  ✅ Intelligent routing (không phải lúc nào cũng full pipeline)
  ✅ Explicit context passing giữa agents
  ✅ Single responsibility per agent
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt, IntPrompt
from rich.table import Table

# Load env
env_path = Path(__file__).parent.parent / ".env"
load_dotenv(dotenv_path=env_path)

from orchestrator import AgentOrchestrator

console = Console()

# ─── CẤU HÌNH LLM CONFIGS ────────────────────────────────────────────────────

def build_llm_configs() -> dict:
    """
    Mỗi agent có thể dùng model khác nhau.
    Explorer → Haiku/Gemini (đọc file, không cần thông minh cao)
    Architect → Sonnet (cần reasoning tốt)
    Coder → Sonnet Coding (chuyên viết code)
    """
    base_url = os.getenv("CHIASE_GPU_BASE_URL", "")

    return {
        "haiku": {
            "model": os.getenv("MODEL_HAIKU"),
            "base_url": base_url,
            "api_key": os.getenv("CHIASE_GPU_API_KEY_HAIKU"),
            "temperature": 0.1
        },
        "sonnet": {
            "model": os.getenv("MODEL_SONNET_REQ"),
            "base_url": base_url,
            "api_key": os.getenv("CHIASE_GPU_API_KEY_SONNET"),
            "temperature": 0.2
        },
        "sonnet_coding": {
            "model": os.getenv("MODEL_SONNET_CODING"),
            "base_url": base_url,
            "api_key": os.getenv("CHIASE_GPU_API_KEY_SONNET_CODING"),
            "temperature": 0.1
        },
        "gemini_free": {
            "provider": "gemini",
            "model": "gemini-2.5-flash-lite", # hoặc gemini-2.5-flash
            "api_key": os.getenv("GEMINI_API_KEY"),
            "temperature": 0.1
        }
    }

# ─── DANH SÁCH DỰ ÁN ─────────────────────────────────────────────────────────

PROJECTS = {
    1: {"name": "ITS Mobile Smart Production", "path": r"D:\work_place\Tablet\its.mobile.smartproduction"},
    2: {"name": "Dự án Khác (Nhập tay)", "path": "MANUAL"}
}

# ─── MAIN ─────────────────────────────────────────────────────────────────────

def main():
    console.print(Panel(
        "[bold green]🤖 AI COMMANDER — Sub-agent System[/bold green]\n"
        "[dim]Isolated context · Tool restriction · Smart routing[/dim]",
        border_style="green"
    ))

    # ── Chọn dự án ────────────────────────────────────────────────────────────
    console.print("\n[bold yellow]Chọn dự án:[/bold yellow]")
    table = Table(show_header=False, box=None, padding=(0, 2))
    for key, info in PROJECTS.items():
        table.add_row(f"[cyan]{key}.[/cyan]", info["name"], f"[dim]{info['path']}[/dim]")
    console.print(table)

    choice = IntPrompt.ask("\nSố thứ tự", default=1)

    if PROJECTS[choice]["path"] == "MANUAL":
        selected_path = Prompt.ask("[bold cyan]Nhập đường dẫn tuyệt đối[/bold cyan]")
    else:
        selected_path = PROJECTS[choice]["path"]

    if not os.path.exists(selected_path):
        console.print(f"[bold red]❌ Đường dẫn không tồn tại: {selected_path}[/bold red]")
        sys.exit(1)

    # ── Khởi tạo Orchestrator ─────────────────────────────────────────────────
    llm_configs = build_llm_configs()
    orchestrator = AgentOrchestrator(
        project_path=selected_path,
        llm_configs=llm_configs
    )

    console.print(Panel(
        f"[bold]Project:[/bold] {selected_path}\n\n"
        "[dim]Routing tự động:\n"
        "  • 'phân tích/xem cấu trúc' → Explorer only\n"
        "  • 'sửa lỗi/fix bug nhỏ' → Coder only\n"
        "  • Tính năng mới/phức tạp → Full pipeline (3 agents)[/dim]",
        title="Đã kết nối",
        border_style="blue"
    ))

    # ── Vòng lặp lệnh ─────────────────────────────────────────────────────────
    while True:
        try:
            req = Prompt.ask("\n[bold magenta]Lệnh[/bold magenta]")

            if req.lower() in ["exit", "quit", "q"]:
                console.print("[dim]Thoát.[/dim]")
                break

            if not req.strip():
                continue

            result = orchestrator.run(req)
            console.print(Panel(result, title="✅ Kết quả", border_style="green"))

        except KeyboardInterrupt:
            console.print("\n[bold red]⛔ Đã dừng task.[/bold red]")
            continue
        except Exception as e:
            console.print(f"\n[bold red]❌ Lỗi:[/bold red] {str(e)}")
            import traceback
            console.print(f"[dim]{traceback.format_exc()}[/dim]")


if __name__ == "__main__":
    main()