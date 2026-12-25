#!/bin/sh
# Parsec OLE - Modo Anti-Eco (Discord) para PipeWire/PulseAudio
# Uso:
#   sh scripts/parsec-audio-sink.sh       # ativa o sink virtual parsec_audio
#   sh scripts/parsec-audio-sink.sh --off # desativa e limpa
set -eu

if [ "${1:-}" = "--off" ]; then
    pactl unload-module module-loopback 2>/dev/null || true
    pactl unload-module module-null-sink 2>/dev/null || true
    echo "Sink virtual desativado."
    exit 0
fi

# Cria sink virtual dedicado ao que sera transmitido pelo Parsec OLE
pactl load-module module-null-sink sink_name=parsec_audio sink_properties=device.description="Parsec_Audio_(Jogos)" >/dev/null
# Encaminha esse audio para o seu fone padrao para voce ouvir normalmente
pactl load-module module-loopback source=parsec_audio.monitor sink=@DEFAULT_SINK@ latency_msec=10 >/dev/null

echo "OK: Sink 'Parsec_Audio_(Jogos)' criado."
echo "1. Deixe o Discord no seu FONE normal."
echo "2. No pavucontrol (Reproducao), mande apenas os jogos/apps para 'Parsec_Audio_(Jogos)'."
echo "3. O Parsec OLE capturara SOMENTE 'parsec_audio.monitor' — zero eco no Discord!"
