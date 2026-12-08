import Base

def defer_command(argv: List<String>) -> IO(U32):
  import "./resources.c"

def cancel_cleanup(token: U32) -> IO(Unit):
  import "./resources.c"

def finish_task(status: U32) -> IO(Unit):
  import "./resources.c"

# OSC 7501 program status; an empty message repeats the task's own.
def report_status(state: String, kind: String, message: String) -> IO(Unit):
  import "./resources.c"
