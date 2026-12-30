from datetime import datetime
import inspect
import os

#program_name = os.path.basename(__file__)
# ANSI Color Modifiers
RED     = "\033[91m"
GREEN   = "\033[92m"
YELLOW  = "\033[93m"
BLUE    = "\033[94m"
MAGENTA = "\033[95m"
CYAN    = "\033[96m"
RESET   = "\033[0m"

def debug(msg=None):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]

    caller_frame = inspect.currentframe().f_back
    program_name = os.path.basename(caller_frame.f_code.co_filename)
    
    print(f"[{timestamp}] {program_name}: {msg}{RESET}", flush=True)