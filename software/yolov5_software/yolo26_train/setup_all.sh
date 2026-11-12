#!/bin/bash
# v2: venv 方案 + 错误门控（任何一步失败立即停在 error 阶段）
set -x
cd ~/yolo26_train
echo "env" > phase.txt
die() { echo "error: $1" > phase.txt; tail -20 setup.log > error.log; exit 1; }

# 0. 清理残留
[ -d ~/miniconda3/envs/yolo26 ] && rm -rf ~/miniconda3/envs/yolo26
pkill -f "train_yolo26n.py" 2>/dev/null

# 1. venv 环境（miniconda python 建 venv——系统 python3 缺 ensurepip）
VENV=~/yolo26_venv
if [ ! -x $VENV/bin/python ]; then
    ~/miniconda3/bin/python3 -m venv $VENV >> setup.log 2>&1 || die "venv create"
fi
PIP="$VENV/bin/pip"
PY="$VENV/bin/python"
$PY -c "import ultralytics" 2>/dev/null || \
    $PIP install -q ultralytics -i https://pypi.tuna.tsinghua.edu.cn/simple >> setup.log 2>&1 || die "pip ultralytics"

CUDA_OK=$($PY -c "import torch;print(torch.cuda.is_available())" 2>&1)
echo "cuda check: $CUDA_OK" >> setup.log
if [ "$CUDA_OK" != "True" ]; then
    # 最新 torch 用 CUDA>12.8 编译而驱动 570 仅支持 12.8 → 固定 torch 2.6.0(默认 cu124 构建, 清华源)
    $PIP install -q "torch==2.6.0" -i https://pypi.tuna.tsinghua.edu.cn/simple >> setup.log 2>&1 || die "torch pin 2.6.0"
    CUDA_OK=$($PY -c "import torch;print(torch.cuda.is_available())" 2>&1)
    [ "$CUDA_OK" = "True" ] || die "cuda unavailable: $CUDA_OK"
fi
echo "VERIFIED: $($PY -c 'import torch,ultralytics;print(torch.__version__,ultralytics.__version__)' 2>&1)" >> setup.log

# 2. 数据集（已就绪, 幂等校验）
echo "data" > phase.txt
N=$(find ~/yolo26_seaships -name '*.jpg' | wc -l)
[ "$N" = "7000" ] || die "jpg=$N"
[ -f ~/yolo26_seaships/seaships_done ] || die "seaships_done missing"

# 3. 标签
echo "labels" > phase.txt
if [ ! -f labels_done ]; then
    $PY gen_labels.py >> setup.log 2>&1 || die "gen_labels"
    cp seaships.yaml ~/yolo26_seaships/seaships.yaml
    touch labels_done
fi
L=$(ls ~/yolo26_seaships/labels 2>/dev/null | wc -l)
[ "$L" = "7000" ] || die "labels=$L"

# 4. 训练
echo "train" > phase.txt
rm -f train_done
setsid nohup $PY train_yolo26n.py 0 > train.log 2>&1 < /dev/null &
sleep 20
pgrep -f "train_yolo26n.py" > /dev/null || die "train not started"
echo "TRAIN RUNNING" >> setup.log
