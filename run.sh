#!/usr/bin/env bash
# 一键启动脚本（本地开发用）
set -e
cd "$(dirname "$0")"

# 自动创建虚拟环境
if [ ! -d ".venv" ]; then
  python3 -m venv .venv
fi

# shellcheck disable=SC1091
source .venv/bin/activate

pip install -q -r requirements.txt

# 默认端口 8000，可通过 PORT 环境变量覆盖
PORT="${PORT:-8000}"

echo "▶ 后端启动: http://127.0.0.1:${PORT}"
echo "▶ 接口文档: http://127.0.0.1:${PORT}/docs"
uvicorn app.main:app --reload --host 0.0.0.0 --port "${PORT}"
