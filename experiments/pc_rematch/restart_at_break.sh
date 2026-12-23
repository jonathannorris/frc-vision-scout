#!/bin/bash
# restart_at_break.sh: on the PC. Starts the run again (new queue.json) in the pause between two holds of the card, when no step is cut off.
R=$HOME/frc-rematch; L=$HOME/frc-cmp-lock; n=$(grep -c "GPU lock released" $R/logs/queue.log)
while [ "$(grep -c "GPU lock released" $R/logs/queue.log)" = "$n" ] || [ -e $L ]; do sleep 0.3; done
systemctl --user restart frc-rematch; echo "$(date '+%F %T') started again between two holds"
