#!/usr/bin/env bash
# IPs da Cloudflare no Caddy e no firewall, na VPS (como root). Instalado em /usr/local/sbin/cloudflare-ips pelo
# deploy-remoto.sh e chamado pelo timer semanal (atendimento-cloudflare-ips.timer) e pelo dono, uma vez, ao ligar a Cloudflare.
#
#   cloudflare-ips.sh --so-caddy  baixa as faixas oficiais, valida e regrava /etc/caddy/cloudflare/ips.caddy (reload do
#                                 Caddy so se mudou). NAO mexe no ufw e nao cria a marca. E o passo anterior a nuvem
#                                 laranja: com a nuvem cinza ninguem chega por IP da Cloudflare, entao e inofensivo.
#   cloudflare-ips.sh             completo: o mesmo do --so-caddy e deixa 80/443 abertas SO para essas faixas no ufw;
#                                 no fim grava a marca /etc/caddy/cloudflare/ufw-fechado
#   cloudflare-ips.sh --timer     o que o service semanal chama: com a marca, age como o completo; sem ela, como --so-caddy
#   cloudflare-ips.sh --abrir     emergencia: reabre 80/443 para todos e remove a marca (o timer passa a so atualizar o
#                                 Caddy e nao fecha de novo; para fechar outra vez, rode cloudflare-ips)
#
# Lista invalida (curl falhou, linha que nao e CIDR, menos de 10 faixas IPv4 ou nenhuma IPv6): sai com erro SEM mexer
# em nada (nem arquivo, nem ufw, nem Caddy). O SSH (22) nunca e tocado.
# Variaveis so para os testes: CF_CADDY_DIR, CF_URL_V4, CF_URL_V6.
set -euo pipefail

DIR="${CF_CADDY_DIR:-/etc/caddy/cloudflare}"
ARQUIVO="$DIR/ips.caddy"
# Marca de "ufw fechado para a Cloudflare". Sem a extensao .caddy: o Caddyfile importa $DIR/*.caddy.
MARCA="$DIR/ufw-fechado"
URL_V4="${CF_URL_V4:-https://www.cloudflare.com/ips-v4}"
URL_V6="${CF_URL_V6:-https://www.cloudflare.com/ips-v6}"
MIN_V4=10
COMENTARIO=cloudflare

erro() {
  echo "cloudflare-ips: $*" >&2
  exit 1
}

abrir() {
  ufw allow 80/tcp
  ufw allow 443/tcp
  rm -f "$MARCA"
  echo "80/443 abertas para todos. O timer nao fecha de novo (so atualiza o Caddy);"
  echo "para fechar, rode cloudflare-ips."
}

# Imprime as faixas do texto (uma por linha, sem CR nem linhas em branco).
limpar() { tr -d '\r' | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' -e '/^$/d'; }

cidr_v4_valido() {
  local faixa="$1" ip prefixo octeto
  [[ "$faixa" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}/[0-9]{1,2}$ ]] || return 1
  ip="${faixa%/*}"
  prefixo="${faixa#*/}"
  [ "$prefixo" -le 32 ] || return 1
  local IFS=.
  for octeto in $ip; do
    [ "$((10#$octeto))" -le 255 ] || return 1
  done
}

cidr_v6_valido() {
  local faixa="$1" ip prefixo
  [[ "$faixa" =~ ^[0-9a-fA-F:]+/[0-9]{1,3}$ ]] || return 1
  ip="${faixa%/*}"
  prefixo="${faixa#*/}"
  [[ "$ip" == *:* ]] || return 1
  [ "$prefixo" -le 128 ] || return 1
}

baixar() {
  local url="$1" texto
  texto="$(curl -fsS "$url")" || erro "nao consegui baixar $url"
  printf '%s\n' "$texto" | limpar
}

# Modo: "completo" (Caddy + ufw + marca) ou "so-caddy".
case "${1:-}" in
  "") MODO=completo ;;
  --so-caddy) MODO=so-caddy ;;
  --timer)
    if [ -f "$MARCA" ]; then MODO=completo; else MODO=so-caddy; fi
    ;;
  --abrir)
    abrir
    exit 0
    ;;
  *) erro "uso: cloudflare-ips.sh [--so-caddy | --timer | --abrir]" ;;
esac

# 1. Baixar e validar TUDO antes de mexer em qualquer coisa.
V4=()
V6=()
while IFS= read -r faixa; do
  [ -n "$faixa" ] || continue
  cidr_v4_valido "$faixa" || erro "faixa IPv4 invalida: $faixa"
  V4+=("$faixa")
done < <(baixar "$URL_V4")
while IFS= read -r faixa; do
  [ -n "$faixa" ] || continue
  cidr_v6_valido "$faixa" || erro "faixa IPv6 invalida: $faixa"
  V6+=("$faixa")
done < <(baixar "$URL_V6")
[ "${#V4[@]}" -ge "$MIN_V4" ] || erro "so ${#V4[@]} faixas IPv4 (minimo $MIN_V4); nada foi alterado"
[ "${#V6[@]}" -ge 1 ] || erro "nenhuma faixa IPv6; nada foi alterado"
TODAS=("${V4[@]}" "${V6[@]}")

# 2. Trecho do Caddy (escrita atomica; reload so se mudou; se o reload falhar, volta o arquivo anterior).
mkdir -p "$DIR"
NOVO="$(mktemp "$DIR/.ips.caddy.XXXXXX")"
trap 'rm -f "$NOVO"' EXIT
{
  echo "# Gerado por cloudflare-ips.sh. Nao edite: a proxima rodada sobrescreve."
  echo "trusted_proxies static ${TODAS[*]}"
  echo "client_ip_headers CF-Connecting-IP"
} >"$NOVO"
chmod 644 "$NOVO"
if ! cmp -s "$NOVO" "$ARQUIVO" 2>/dev/null; then
  ANTIGO=""
  if [ -f "$ARQUIVO" ]; then
    ANTIGO="$(mktemp "$DIR/.ips.caddy.antigo.XXXXXX")"
    cp -p "$ARQUIVO" "$ANTIGO"
  fi
  mv -f "$NOVO" "$ARQUIVO"
  if ! systemctl reload caddy; then
    if [ -n "$ANTIGO" ]; then mv -f "$ANTIGO" "$ARQUIVO"; else rm -f "$ARQUIVO"; fi
    erro "o Caddy nao recarregou; arquivo anterior restaurado e o ufw nao foi alterado"
  fi
  [ -z "$ANTIGO" ] || rm -f "$ANTIGO"
  echo "ips.caddy atualizado e Caddy recarregado"
fi

[ "$MODO" = completo ] || exit 0

# 3. ufw: libera cada faixa em 80/443, tira as regras da Cloudflare que sairam da lista e, por ultimo, o acesso geral.
for faixa in "${TODAS[@]}"; do
  ufw allow from "$faixa" to any port 80,443 proto tcp comment "$COMENTARIO"
done
while IFS= read -r antiga; do
  [ -n "$antiga" ] || continue
  case " ${TODAS[*]} " in
    *" $antiga "*) ;;
    *) ufw delete allow from "$antiga" to any port 80,443 proto tcp ;;
  esac
done < <(ufw show added | sed -n "s/^ufw allow from \([^ ]*\) to any port 80,443 proto tcp comment '$COMENTARIO'\$/\1/p")
ufw delete allow 80/tcp || true
ufw delete allow 443/tcp || true
echo "ufw: 80/443 so para a Cloudflare (${#TODAS[@]} faixas)"
mkdir -p "$DIR"
: >"$MARCA"
