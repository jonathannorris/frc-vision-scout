# source env86.sh [cpu]: experiment 86 environment (env85.sh pattern). Code = git archive of main e8219f3 (src only; NO
# data/tba, so no real schedule or official record is readable). Everything is read and written under $X only:
# videos in $X/videos (simulated keys), outputs in $X/data. No NAS video tree (FRC_NAS_DIR points at an empty folder),
# no matcher model or library set (the real photo library is out of the picture; main run = --identity-mode reader).
X=/home/deck/exp86_sim_truth_eval
unset CUDA_VISIBLE_DEVICES HIP_VISIBLE_DEVICES
source $HOME/frc-train/env.sh
source $HOME/frc-train/identity/venv/bin/activate
for v in $(env | grep -oE "^FRC_[A-Z0-9_]+"); do unset $v; done
export HF_HOME=$HOME/frc-train/identity/hf HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 USE_HUB_KERNELS=NO YOLO_OFFLINE=1
export PYTHONPATH=${X86_CODE:-$X/code/src}:$X/scripts PYTHONUNBUFFERED=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2
export PYTHONDONTWRITEBYTECODE=1 TMPDIR=$X/tmp MPLCONFIGDIR=$X/tmp/mpl YOLO_CONFIG_DIR=$X/tmp/yolo
export FRC_OUT_DIR=${X86_OUT:-$X/data/out} FRC_WORK_DIR=${X86_WORK:-$X/data/work} FRC_DASH_DIR=${X86_DASH:-$X/data/dash}
export FRC_VIDEO_DIR=${X86_VIDEOS:-$X/videos} FRC_NAS_DIR=$X/empty_nas
# the site s reader settings ("version C"): fine-tuned adapter + end views, margin 10; other reader values = batch defaults
export FRC_IDENTITY_MARGIN=10 FRC_IDENTITY_ENDVIEW=1
export FRC_IDENTITY_ADAPTER=$HOME/frc-match-tracker/data/work/identity_models/ft_legible_r8_ckpt_step003200.pt
export FRC_VIEWS_TRACKER=${X86_VIEWS:-1}
export FRC_DETECT_CUDNN=off
# the stand-alone view pass reads FRC_DETECT_DEVICE itself (unset = CPU); the batch sets auto on its own
export FRC_DETECT_DEVICE=auto
mkdir -p $TMPDIR $MPLCONFIGDIR $YOLO_CONFIG_DIR
if [ "$1" = cpu ]; then export CUDA_VISIBLE_DEVICES="" HIP_VISIBLE_DEVICES="" FRC_DETECT_DEVICE=cpu; fi
