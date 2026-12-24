# settings for the California camera fits (San Francisco, Silicon Valley): no card, own folder
. $HOME/frc-rematch/tools/venue_env.sh; V=$HOME/frc-rematch/venue_ca; N=$HOME/frc-season-queue/new
export PYTHONPATH=$R/code_first/src FRC_OUT_DIR=$V/out FRC_WORK_DIR=$V/work FRC_DASH_DIR=$V/dash FRC_MATCHER_LIBRARY=$V/work/library_match TMPDIR=$V/tmp MPLCONFIGDIR=$V/tmp/mpl; cd $V
