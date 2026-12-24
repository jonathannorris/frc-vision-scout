#!/bin/bash
# fit_chain.sh: the camera fits of the next events one after another (one side job at a time): Tallahassee when Mid-Atlantic's are done, then Consumers Energy and DTE (paused units go on), then New York.
cd ~/frc-rematch; export FVS_CODE=code_fit
while [ "$(systemctl --user is-active frc-rematch-mrcmp)" = active ]; do sleep 30; done
bash tools/venue_rest3.sh 2026flta 2026flta_qm17 venue_fl 81 r2 >> logs/flta_rest.log 2>&1
systemctl --user thaw frc-rematch-micmp2; systemctl --user thaw frc-rematch-micmp1
while systemctl --user -q is-active frc-rematch-micmp2 || systemctl --user -q is-active frc-rematch-micmp1; do sleep 60; done
bash tools/venue_rest3.sh 2026nytr 2026nytr_qm37 venue_ny 94 r2 >> logs/nytr_rest.log 2>&1
