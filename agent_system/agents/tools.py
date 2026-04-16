"""
Tool Registry — Mỗi tool có:
  - fn: hàm Python thực thi
  - schema: JSON schema để LLM biết cách gọi

Tool restriction được enforce tại SubAgent.__init__:
  Explorer chỉ được: read_file, list_directory
  Architect không được tool nào (pure reasoning)
  Coder được: read_file, write_file, edit_file
"""

import os
import re
from pathlib import Path


# ─── TOOL IMPLEMENTATIONS ────────────────────────────────────────────────────

def list_directory(path: str, max_depth: int = 2) -> str:
    """Liệt kê thư mục, tối đa max_depth levels"""
    result = []
    base = Path(path)
    if not base.exists():
        return f"❌ Đường dẫn không tồn tại: {path}"

    def _scan(p: Path, depth: int, prefix: str = ""):
        if depth > max_depth:
            result.append(f"{prefix}... (bị giới hạn depth)")
            return
        try:
            items = sorted(p.iterdir(), key=lambda x: (x.is_file(), x.name))
            for i, item in enumerate(items):
                is_last = i == len(items) - 1
                connector = "└── " if is_last else "├── "
                icon = "📁" if item.is_dir() else "📄"
                result.append(f"{prefix}{connector}{icon} {item.name}")
                if item.is_dir() and item.name not in ['.git', 'node_modules', '__pycache__', 'bin', 'obj', '.vs']:
                    extension = "    " if is_last else "│   "
                    _scan(item, depth + 1, prefix + extension)
        except PermissionError:
            result.append(f"{prefix}[Permission Denied]")

    result.append(f"📂 {base.name}/")
    _scan(base, 1)
    return "\n".join(result)


def read_file(file_path: str, max_lines: int = 200) -> str:
    """Đọc nội dung file, giới hạn số dòng để tránh context overflow"""
    p = Path(file_path)
    if not p.exists():
        return f"❌ File không tồn tại: {file_path}"
    if not p.is_file():
        return f"❌ Không phải file: {file_path}"

    # Chỉ đọc file text
    ALLOWED_EXTENSIONS = {
        '.py', '.cs', '.java', '.ts', '.tsx', '.js', '.jsx',
        '.dart', '.kt', '.swift', '.go', '.rs',
        '.json', '.yaml', '.yml', '.xml', '.toml', '.ini', '.env',
        '.md', '.txt', '.sql', '.html', '.css', '.scss'
    }
    if p.suffix.lower() not in ALLOWED_EXTENSIONS:
        return f"⚠️ File type '{p.suffix}' không hỗ trợ đọc trực tiếp."

    try:
        with open(p, 'r', encoding='utf-8', errors='replace') as f:
            lines = f.readlines()

        if len(lines) > max_lines:
            half = max_lines // 2
            content = (
                f"[File có {len(lines)} dòng — hiển thị {max_lines} dòng đầu/cuối]\n\n"
                + "".join(lines[:half])
                + f"\n... [{len(lines) - max_lines} dòng bị ẩn] ...\n\n"
                + "".join(lines[-half:])
            )
        else:
            content = "".join(lines)

        return f"📄 {file_path} ({len(lines)} dòng):\n```\n{content}\n```"
    except Exception as e:
        return f"❌ Lỗi đọc file: {e}"


def write_file(file_path: str, content: str, create_dirs: bool = True) -> str:
    """Ghi nội dung vào file (tạo mới hoặc ghi đè)"""
    p = Path(file_path)

    if create_dirs:
        p.parent.mkdir(parents=True, exist_ok=True)

    try:
        with open(p, 'w', encoding='utf-8') as f:
            f.write(content)
        lines = content.count('\n') + 1
        return f"✅ Đã ghi file: {file_path} ({lines} dòng)"
    except Exception as e:
        return f"❌ Lỗi ghi file: {e}"


def edit_file(file_path: str, old_str: str, new_str: str) -> str:
    """Thay thế đoạn text trong file (str_replace)"""
    p = Path(file_path)
    if not p.exists():
        return f"❌ File không tồn tại: {file_path}"

    try:
        with open(p, 'r', encoding='utf-8') as f:
            content = f.read()

        count = content.count(old_str)
        if count == 0:
            return f"❌ Không tìm thấy đoạn text cần thay thế trong {file_path}"
        if count > 1:
            return f"❌ Tìm thấy {count} chỗ giống nhau — hãy cung cấp đoạn text unique hơn"

        new_content = content.replace(old_str, new_str, 1)
        with open(p, 'w', encoding='utf-8') as f:
            f.write(new_content)

        return f"✅ Đã sửa file: {file_path}"
    except Exception as e:
        return f"❌ Lỗi sửa file: {e}"


# ─── SCHEMAS (JSON Schema format cho LLM) ───────────────────────────────────

TOOL_REGISTRY = {
    "list_directory": {
        "fn": list_directory,
        "schema": {
            "name": "list_directory",
            "description": "Liệt kê cấu trúc thư mục dự án. Dùng để khám phá codebase.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Đường dẫn tuyệt đối đến thư mục"},
                    "max_depth": {"type": "integer", "description": "Độ sâu tối đa (mặc định: 2)", "default": 2}
                },
                "required": ["path"]
            }
        }
    },

    "read_file": {
        "fn": read_file,
        "schema": {
            "name": "read_file",
            "description": "Đọc nội dung file. Dùng để hiểu code conventions và patterns.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string", "description": "Đường dẫn tuyệt đối đến file"},
                    "max_lines": {"type": "integer", "description": "Số dòng tối đa (mặc định: 200)", "default": 200}
                },
                "required": ["file_path"]
            }
        }
    },

    "write_file": {
        "fn": write_file,
        "schema": {
            "name": "write_file",
            "description": "Tạo file mới hoặc ghi đè file hiện có. Chỉ dùng khi đã có code hoàn chỉnh.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string", "description": "Đường dẫn tuyệt đối đến file"},
                    "content": {"type": "string", "description": "Nội dung đầy đủ của file"},
                    "create_dirs": {"type": "boolean", "description": "Tự tạo thư mục cha nếu chưa có", "default": True}
                },
                "required": ["file_path", "content"]
            }
        }
    },

    "edit_file": {
        "fn": edit_file,
        "schema": {
            "name": "edit_file",
            "description": "Sửa một đoạn code cụ thể trong file. Dùng khi chỉ cần thay đổi nhỏ.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string", "description": "Đường dẫn tuyệt đối đến file"},
                    "old_str": {"type": "string", "description": "Đoạn text cần thay thế (phải unique trong file)"},
                    "new_str": {"type": "string", "description": "Đoạn text mới"}
                },
                "required": ["file_path", "old_str", "new_str"]
            }
        }
    }
}