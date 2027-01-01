#!/usr/bin/env bash
# Envia o commit do robô para a main, com até 5 tentativas.
# Antes, um conflito na 1ª tentativa deixava o rebase aberto e as outras nunca funcionavam.
set -u
for i in 1 2 3 4 5; do
  if git pull --rebase origin main; then
    git push origin HEAD:main && exit 0
  else
    git rebase --abort 2>/dev/null || true
  fi
  sleep "${ESPERA:-5}"
done
echo "não consegui enviar depois de 5 tentativas"
exit 1
