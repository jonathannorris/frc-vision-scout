# settings for the Israel camera fits: main 10c4ed5 (reads 720p), videos from R2, no card, own folder
. $HOME/frc-rematch/tools/venue_env.sh; V=$HOME/frc-rematch/venue_is; N=$HOME/frc-season-queue/new; mkdir -p $V/out $V/work $V/dash $V/tmp/mpl; [ -e $V/work/models ] || ln -s $R/data/work/models $V/work/models
export PYTHONPATH=$R/code_test/src FRC_NAS_DIR="$HOME/nas/Backup/FRC Match Tracker Data/videos_r2_2026" FRC_OUT_DIR=$V/out FRC_WORK_DIR=$V/work FRC_DASH_DIR=$V/dash FRC_MATCHER_LIBRARY=$V/work/library_match TMPDIR=$V/tmp MPLCONFIGDIR=$V/tmp/mpl; cd $V
