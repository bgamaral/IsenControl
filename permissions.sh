#!/bin/sh
# Passo opcional, executado explicitamente pelo usuário com sudo.
set -eu
if [ "$(id -u)" -ne 0 ]; then
    printf '%s\n' 'Execute este passo de permissões com sudo sh permissions.sh.' >&2
    exit 1
fi
if ! command -v udevadm >/dev/null 2>&1; then
    printf '%s\n' 'Este sistema não oferece udevadm. Configure o acesso ao tty/hidraw pelo mecanismo local.' >&2
    exit 1
fi
mkdir -p /etc/udev/rules.d
cat > /etc/udev/rules.d/70-isencontrol.rules <<'RULES'
# Acesso para o usuário da sessão gráfica ativa. Não libera os dispositivos globalmente.
SUBSYSTEM=="tty", ATTRS{idVendor}=="1a86", ATTRS{idProduct}=="7523", TAG+="uaccess"
SUBSYSTEM=="hidraw", ATTRS{idVendor}=="0b05", ATTRS{idProduct}=="19af", TAG+="uaccess"
RULES
udevadm control --reload-rules
udevadm trigger --action=change --subsystem-match=tty
udevadm trigger --action=change --subsystem-match=hidraw
printf '%s\n' 'Regras instaladas. Reconecte os dispositivos ou entre novamente na sessão gráfica se necessário.'
