#!/usr/bin/env bash

set -e

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_ROOT"

VENV_DIR=".venv"

if [ ! -d "$VENV_DIR" ]; then
  echo "创建虚拟环境 $VENV_DIR ..."
  python3 -m venv "$VENV_DIR"
fi

echo "激活虚拟环境 ..."
source "$VENV_DIR/bin/activate"

pip install --upgrade pip

echo "安装依赖 ..."
pip install -r requirements.txt

echo "启动 Flask 应用 ..."
python run.py

