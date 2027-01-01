# Parsec OLE (Open Linux Edition)

Fork experimental do [Open-Parsec-for-Linux](https://github.com/cottarts/Open-Parsec-for-Linux) (baseado em [Lowlat](https://github.com/nomi-san/lowlat)) que permite usar uma máquina Linux como **host** para clientes Parsec.

> **Aviso:** Projeto independente, sem afiliação ou garantia de compatibilidade com a Parsec/Unity. Licença MIT (o ícone herdado mantém aviso GPL-3.0 em `apps/control/assets/NOTICE.md`).

## Melhorias deste fork

- **Suporte a AMD / KDE Plasma 10-bit (`AR30` / `XR30`)** em `crates/capture/src/vulkan.rs`.
- **Correção de tela preta / corrupção DCC (RADV / Vega)** em `crates/capture/src/convert.rs` e `vulkan.rs` (`GENERAL` + release barrier para `QUEUE_FAMILY_FOREIGN_EXT`).
- **Correção de vazamento de file descriptor** em `crates/host/src/display.rs` ao falhar com `UnknownFormat` / `NoMemoryType`.
- **Instalador multi-distro** (`install.sh`): detecta automaticamente **Debian/Ubuntu** (`apt`), **Arch/CachyOS/Manjaro** (`pacman`), **Fedora/RHEL** (`dnf`) e **openSUSE** (`zypper`), com detecção básica de GPU e aviso de firewall (`ufw`/`firewalld`).
- **Nova interface GTK 3** em tema dark esmeralda com `apps/control/theme.css` separado (`@define-color` no topo para fácil edição manual).
- **Tradução PT-BR** em `apps/control/i18n.py` (mantendo `English` e `Français`).
- **Botão “Copiar convite”**, badge **Online/Offline**, métricas em cards individuais e rótulo genérico **Uso do encoder**.
- **Aprovação local de conexão** (**Aceitar / Recusar**) com `pending.json` (`0400`) e `decision.json` (`0600`) restritos ao dono (`CAP_CHOWN`).
- **Aba Amigos com permissões em tempo real** (**Teclado**, **Mouse**, **Gamepad**) aplicadas instantaneamente via canal local e histórico automático sem duplicação.
- **Modo anti-eco para qualquer app**: em Configurações, ligue os apps que não devem ir para o Parsec (`apps/control/anti_echo.py`).
- **Entrada automática por amigo**: na aba Amigos ligue “Entrar automaticamente”, ou use “Sempre aceitar” no pedido de conexão.
- **Até 4 convidados simultâneos** (`--max-guests 4`) e `host_peer_id` salvo separado do token de sessão.
- **Suporte a KDE Plasma (`kscreen-doctor -j`)** e seletor de **Monitor principal** na aba Configurações.
- **Compatibilidade com NVIDIA** mantida via backends nativos `nvenc` / `cuda`.

## Instalação

```sh
git clone https://github.com/lerdo01/parsec-ole.git
cd parsec-ole
./install.sh --check   # verifica plataforma e GPU sem alterar nada
./install.sh           # instala dependências, serviço systemd, atalho no menu e faz login
```

Após instalar, o **Parsec OLE** aparece no menu de aplicativos e na bandeja do sistema.

### Firewall (se ativo)
Libere a faixa UDP `9000:9010`:
```sh
# UFW
sudo ufw allow 9000:9010/udp comment "Parsec OLE"
# firewalld
sudo firewall-cmd --permanent --add-port=9000-9010/udp && sudo firewall-cmd --reload
```

### Arch / CachyOS
Um `PKGBUILD` base está disponível em `packaging/arch/PKGBUILD`.

## Apoie o projeto

Se o **Parsec OLE** te ajudou e você quiser apoiar o desenvolvimento contínuo:

- **Pix (chave aleatória):** `b725cb47-ebfd-4905-ab13-2f1cac3601ca`
- **Nome:** Iarley de Jesus Santos
- **Banco:** Nubank
