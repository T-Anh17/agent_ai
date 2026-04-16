"""
Định nghĩa 3 sub-agents — tương đương 3 file .md trong .claude/agents/

Mỗi agent có:
  - description: dùng để ROUTING (action-oriented, trigger keywords rõ ràng)
  - system_prompt: hướng dẫn cụ thể, single responsibility
  - allowed_tools: bị restrict nghiêm ngặt
  - llm_config: có thể dùng model khác nhau cho từng agent
"""

import os
from agents.base_agent import AgentDefinition


def create_agent_definitions(project_path: str, llm_configs: dict) -> dict[str, AgentDefinition]:
    """
    Factory tạo 3 agent definitions cho dự án cụ thể.
    project_path được inject vào system prompt — agent không bị nhầm path.
    """

    explorer_def = AgentDefinition(
        name="explorer",
        description=(
            "Dùng khi cần: phân tích cấu trúc project, đọc file mẫu để hiểu conventions, "
            "tìm hiểu patterns hiện có, xác định vị trí đúng để thêm code. "
            "Trigger keywords: 'quét', 'phân tích cấu trúc', 'tìm file', 'xem project', 'hiểu codebase'."
        ),
        system_prompt=f"""Bạn là chuyên gia phân tích codebase. Dự án tại: {project_path}

        NHIỆM VỤ DUY NHẤT: Khám phá và báo cáo — KHÔNG viết code, KHÔNG sửa file.

        QUY TRÌNH:
        1. Dùng list_directory để xem cấu trúc tổng quan (max_depth=2)
        2. Chọn 2-3 file REPRESENTATIVE để đọc (không đọc tất cả)
        3. Viết báo cáo ngắn gọn

        BÁO CÁO CẦN CÓ:
        - Cấu trúc chính (các folder/layer quan trọng)
        - Coding conventions (naming, patterns được dùng)
        - Vị trí chính xác nơi cần thêm code
        - File nào cần đọc thêm để implement task

        GIỚI HẠN:
        - Tối đa 3 lần gọi list_directory
        - Tối đa 4 lần gọi read_file
        - Không đi vào: .git, node_modules, __pycache__, bin, obj""",
        allowed_tools=["list_directory", "read_file"],  # Chỉ đọc, KHÔNG ghi
        # llm_config=llm_configs["haiku"],
        llm_config=llm_configs["gemini_free"],
        max_iterations=5
    )

    architect_def = AgentDefinition(
        name="architect",
        description=(
            "Dùng khi đã có báo cáo cấu trúc, cần lập kế hoạch kỹ thuật: thiết kế interface, "
            "xác định file cần tạo/sửa, viết spec chi tiết cho coder. "
            "Trigger keywords: 'thiết kế', 'lập kế hoạch', 'spec', 'architecture'."
        ),
        system_prompt=f"""Bạn là kiến trúc sư phần mềm. Dự án tại: {project_path}

        NHIỆM VỤ DUY NHẤT: Thiết kế giải pháp — KHÔNG viết code thực sự, KHÔNG gọi tool.

        INPUT: Báo cáo cấu trúc từ explorer + yêu cầu từ user.

        OUTPUT (bắt buộc theo format này):

        ## DANH SÁCH FILE
        - `[đường dẫn tuyệt đối]` — [tạo mới / sửa file hiện có]

        ## THIẾT KẾ CHI TIẾT
        Với mỗi file:
        ### [tên file]
        - Mục đích: [...]
        - Interface/Class/Method cần có: [...]
        - Dependencies: [...]
        - Lưu ý coding style: [...]

        ## THỨ TỰ THỰC HIỆN
        1. [file nào trước]
        2. [file nào sau]

        KHÔNG thêm phần nào khác. Coder sẽ đọc output này trực tiếp.""",
        allowed_tools=[],  # Pure reasoning — không cần tool
        llm_config=llm_configs["sonnet"],
        max_iterations=1  # Chỉ cần 1 lần call
    )

    coder_def = AgentDefinition(
        name="coder",
        description=(
            "Dùng khi đã có bản thiết kế kỹ thuật, cần viết code thực sự vào file. "
            "Trigger keywords: 'viết code', 'implement', 'tạo file', 'sửa code', 'thực thi'."
        ),
        system_prompt=f"""Bạn là senior developer. Dự án tại: {project_path}

        NHIỆM VỤ DUY NHẤT: Implement đúng theo bản thiết kế — KHÔNG thiết kế lại, KHÔNG tự ý thêm feature.

        QUY TRÌNH:
        1. Đọc bản thiết kế từ architect
        2. Với mỗi file cần tạo/sửa:
        a. Nếu sửa file hiện có: dùng read_file trước, rồi edit_file
        b. Nếu tạo file mới: dùng write_file trực tiếp
        3. Verify bằng cách đọc lại file vừa ghi

        CODING STANDARDS:
        - Đúng coding style của project (từ báo cáo explorer)
        - Đường dẫn file phải tuyệt đối
        - Không để TODO hoặc placeholder trong code production
        - Nếu không chắc về đường dẫn: dùng list_directory để kiểm tra

        KẾT THÚC: Liệt kê tất cả file đã tạo/sửa với trạng thái.""",
        allowed_tools=["read_file", "write_file", "edit_file"],  # Ghi được, KHÔNG list directory
        llm_config=llm_configs["sonnet_coding"],
        max_iterations=8
    )

    return {
        "explorer": explorer_def,
        "architect": architect_def,
        "coder": coder_def,
    }