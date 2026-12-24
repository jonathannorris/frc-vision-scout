#!/bin/bash
# boundary.sh <event>: on the PC, as a unit of its own (ctl boundary <event>). When the event is finished, the run changes to the code in code_next (push_code.sh <commit> next) before
# the next event starts, and reads queue.json again. "boundary.sh <event> same": only the restart, for a changed queue.json. "boundary.sh <event> hold": the new code goes in, but nothing starts until ctl resume. Without a code_next it pauses the run, so that nothing starts with the old code; ctl boundary again, or ctl resume, lets it go on.
R=$HOME/frc-rematch; E=$1; U=frc-rematch
while ! python3 -c "import json,sys;sys.exit('$E' not in json.load(open('$R/state.json')).get('events_done',{}))" 2>/dev/null; do sleep 3; done
# lane2 <next event>: what the second lane has prepared of the next event goes to the first lane; the first lane does the rest
if [ "${2:-}" = lane2 ]; then
  systemctl --user stop $U ${U}2-guard ${U}2 2>/dev/null; python3 $R/tools/lane2.py take "$3"; systemctl --user start $U; echo "$(date '+%F %T') $E is finished: $3 handed over, the run goes on"; exit 0
fi
if [ "${2:-}" = same ]; then systemctl --user restart $U; echo "$(date '+%F %T') $E is finished: restarted with the queue.json of now, code $(cut -c1-7 $R/code/COMMIT)"; exit 0; fi
echo "between two events: waiting for the new code" > $R/PAUSE; echo "$(date '+%F %T') $E is finished"
if [ ! -e $R/code_next/COMMIT ]; then echo "no code_next: the run is paused"; exit 1; fi
( cd $R/code_next && sha256sum --quiet -c CODE.sha256 ) || { echo "code_next is not whole: the run is paused"; exit 1; }
systemctl --user stop $U; o=$(cut -c1-7 $R/code/COMMIT); mv $R/code $R/code_$o && mv $R/code_next $R/code || { echo "could not change the folders"; exit 1; }
if [ "${2:-}" = hold ]; then echo "between two events: the card is promised to another job; go on with ctl resume" > $R/PAUSE; else rm -f $R/PAUSE; fi; systemctl --user start $U; echo "$(date '+%F %T') $o -> $(cut -c1-7 $R/code/COMMIT), the run goes on"
