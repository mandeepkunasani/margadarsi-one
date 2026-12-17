#!/bin/sh
# Start the app. On hosts that set START_CMD (such as Render), run that command;
# otherwise run the image's normal CMD.
if [ -n "$START_CMD" ]; then
  exec sh -c "$START_CMD"
fi
exec "$@"
