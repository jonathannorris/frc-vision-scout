#!/bin/bash
# restart_at_break.sh: on the PC. Starts the run again (new queue.json) in the pause between two holds of the card, when no step is cut off.
# With a code_next (push_code.sh <commit> next) and "restart_at_break.sh code" the run also changes to that code.
R=$HOME/frc-rematch; L=$HOME/frc-cmp-lock; n=$(grep -c "GPU lock released" $R/logs/queue.log)
while [ "$(grep -c "GPU lock released" $R/logs/queue.log)" = "$n" ] || [ -e $L ]; do sleep 0.3; done
if [ "${1:-}" = code ]; then
  cd $R/code_next && sha256sum --quiet -c CODE.sha256 && cd $R || { echo "code_next is not whole: nothing changed"; exit 1; }
  systemctl --user stop frc-rematch; o=$(cut -c1-7 code/COMMIT); mv code code_$o && mv code_next code; systemctl --user start frc-rematch; echo "$(date '+%F %T') between two holds: $o -> $(cut -c1-7 code/COMMIT)"; exit
fi
systemctl --user restart frc-rematch; echo "$(date '+%F %T') started again between two holds"
