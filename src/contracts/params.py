"""Current runtime parameters shared by WIPS components.

These constants mirror the selected parameter-tuning result.  Bootstrap should
eventually load an external configuration and inject equivalent validated
values instead of treating this module as permanent configuration storage.
"""


WINDOW_SIZE = 0.5
WINDOW_STRIDE = 0.25
DEAUTH_COUNT_THRESHOLD = 3
BURST_GAP_SECONDS = 0.1
WARNING_THRESHOLD = 0.3
ATTACK_THRESHOLD = 0.6
ATTACK_COUNT_THRESHOLD = 1

# Product-state timing values that were fixed rather than tuned.
ATTACK_COUNT_WINDOW_SECONDS = 1.0
ATTACK_RECOVERY_SECONDS = 5.0
ATTACK_NOTIFICATION_INTERVAL_SECONDS = 5.0
