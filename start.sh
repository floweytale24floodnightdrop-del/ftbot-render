#!/data/data/com.termux/files/usr/bin/bash
cd "$HOME/storage/shared/Bot[ForTG]"
termux-wake-lock

# при старте один раз убиваем всё старое
pkill -f "python bot.py" 2>/dev/null
sleep 2

FAIL_COUNT=0

while true; do
  echo "===== [$(date '+%Y-%m-%d %H:%M:%S')] ЗАПУСК БОТА =====" >> bot_console.log

  # запускаем в фоне, запоминаем PID
  python -u bot.py >> bot_console.log 2>&1 &
  BOT_PID=$!

  # ждём, пока процесс жив
  wait $BOT_PID
  EXIT_CODE=$?

  echo "[$(date '+%Y-%m-%d %H:%M:%S')] бот упал (код $EXIT_CODE), перезапуск через 5 сек..." >> bot_console.log

  if [ $EXIT_CODE -eq 0 ]; then
    FAIL_COUNT=0
  else
    FAIL_COUNT=$((FAIL_COUNT + 1))
  fi

  if [ $FAIL_COUNT -ge 5 ]; then
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] 5 падений подряд — стоп" >> bot_console.log
    break
  fi

  sleep 5
done