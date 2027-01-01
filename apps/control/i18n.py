"""Interface language: English by default, French on request.

Strings are written in English in the code; FRENCH maps each one to its
translation. The choice is kept in ~/.config/openparsec/ui.json.
"""
import json
from pathlib import Path

from gi.repository import GLib

LANGUAGES = {'en': 'English', 'pt': 'Português (BR)', 'fr': 'Français'}
FILE = Path(GLib.get_user_config_dir()) / 'openparsec' / 'ui.json'


def load_language():
    try:
        value = json.loads(FILE.read_text()).get('language', 'en')
        return value if value in LANGUAGES else 'en'
    except (OSError, ValueError, AttributeError):
        return 'en'


def save_language(value):
    try:
        data = json.loads(FILE.read_text())
        data = data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        data = {}
    data['language'] = value
    FILE.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    FILE.write_text(json.dumps(data, indent=2) + '\n')


LANGUAGE = load_language()


def _(text):
    if LANGUAGE == 'fr':
        return FRENCH.get(text, text)
    if LANGUAGE == 'pt':
        return PORTUGUESE.get(text, text)
    return text


FRENCH = {
    # window and service
    'Connecting to the service…': 'Connexion au service…',
    'Start': 'Démarrer', 'Stop': 'Arrêter', 'Restart': 'Redémarrer',
    'Unapplied changes. Applying restarts the service and disconnects the current session.':
        'Modifications non appliquées. Appliquer redémarre le service et déconnecte la session en cours.',
    'Cancel': 'Annuler', 'Apply': 'Appliquer',
    'Changes discarded.': 'Modifications annulées.',
    'Applying settings and restarting the service…': 'Application des réglages et redémarrage du service…',
    'Settings applied, service restarted.': 'Réglages appliqués, service redémarré.',
    'Could not apply: {}': 'Échec de l’application : {}',
    'Service started.': 'Service démarré.', 'Service stopped.': 'Service arrêté.', 'Service restarted.': 'Service redémarré.',
    'No terminal available for sudo.': 'Aucun terminal disponible pour sudo.',
    'Opened in a terminal: enter your password there.': 'Action ouverte dans un terminal : saisis ton mot de passe là-bas.',
    'Request sent to the host.': 'Demande envoyée à l’hôte.',
    # pages
    'Dashboard': 'Tableau de bord', 'Screens': 'Écrans', 'Profiles': 'Profils', 'Sessions': 'Sessions',
    'Log': 'Journal', 'Settings': 'Réglages',
    # dashboard
    'Parsec client': 'Client Parsec',
    'Main screen': 'Écran principal', 'Second screen': 'Second écran',
    'Screen mode: {}': 'Mode de l’écran : {}',
    'Not streamed': 'Non diffusé', 'Streaming off': 'Diffusion désactivée',
    'Target: {}  ·  {} Mbit/s max.  ·  {}': 'Cible : {}  ·  {} Mbit/s max.  ·  {}',
    'Live performance': 'Performances en direct',
    'Refreshed every 2 seconds while the window is open.': 'Mis à jour toutes les 2 secondes pendant que la fenêtre est ouverte.',
    'NVENC load': 'Charge NVENC', 'Encoding': 'Encodage', 'Network latency': 'Latence réseau',
    'Encoder latency': 'Latence encodeur', 'Encoded streams': 'Flux encodés',
    'Sent: {}': 'Débit envoyé : {}',
    'Native': 'Natif', 'Native ({} Hz)': 'Natif ({} Hz)',
    # live state
    'Online  ·  {} session(s)': 'En ligne  ·  {} session(s)',
    'Online  ·  waiting for a client': 'En ligne  ·  en attente d’un client',
    'Service stopped or unreachable': 'Service arrêté ou injoignable',
    'Offline': 'Hors ligne', 'Waiting': 'En attente', 'Connecting…': 'Connexion…',
    'Clipboard: {}': 'Presse-papiers : {}',
    'active with the owner': 'actif avec le propriétaire', 'ready': 'prêt', 'inactive': 'inactif',
    '  ·  dual screen': '  ·  double écran',
    # screens
    'Mode of each screen, and the FPS, bitrate and codec of each stream. A stream never goes above its screen’s refresh rate.':
        'Mode de chaque écran, et FPS, débit et codec de chaque flux. Un flux ne dépasse jamais la fréquence de son écran.',
    'Reload screens': 'Relire les écrans',
    'Screens unreadable: {}': 'Écrans illisibles : {}',
    'not detected': 'non détecté',
    'Stream this screen': 'Diffuser cet écran',
    '   (current)': '   (actuel)',
    'Switch mode': 'Changer le mode',
    'Screen mode': 'Mode de l’écran',
    'Applied right away on this PC, with 15 s to confirm. ★ = recommended mode.':
        'Appliqué tout de suite sur ce PC, avec 15 s pour confirmer. ★ = mode conseillé.',
    'Stream FPS': 'FPS du flux',
    'Above {} Hz the stream stays capped at {} FPS.': 'Au-delà de {} Hz, le flux reste plafonné à {} FPS.',
    'Max bitrate (Mbit/s)': 'Débit maximal (Mbit/s)',
    'Codec': 'Codec',
    'H.264  (most compatible)': 'H.264  (le plus compatible)',
    'HEVC / H.265  (better picture at the same bitrate)': 'HEVC / H.265  (meilleure image à débit égal)',
    'Falls back to H.264 if the Parsec client cannot decode HEVC.':
        'Repasse en H.264 si le client Parsec ne sait pas décoder le HEVC.',
    'Falls back to H.264 if the Parsec client does not offer HEVC for this screen. Experimental.':
        'Repasse en H.264 si le client Parsec ne propose pas le HEVC pour cet écran. Expérimental.',
    'Custom resolutions': 'Résolutions personnalisées',
    'Width': 'Largeur', 'Height': 'Hauteur', 'Hz': 'Hz',
    'Add and try': 'Ajouter et essayer',
    'Remove': 'Supprimer',
    'Restore my custom resolutions': 'Réactiver mes résolutions',
    'Added to the screen’s EDID (reduced blanking timings). They disappear when the PC restarts; one click brings them back. A screen may refuse a mode: you have 15 s to confirm.':
        'Ajoutées à l’EDID de l’écran (timings à blanking réduit). Elles disparaissent au redémarrage du PC ; un clic les réactive. Un écran peut refuser un mode : tu as 15 s pour confirmer.',
    'None yet.': 'Aucune pour l’instant.',
    'Not active since the last restart': 'Inactive depuis le dernier redémarrage',
    'Needs the one-time install (Settings page).': 'Nécessite l’installation unique (page Réglages).',
    'Updating the screen’s modes…': 'Mise à jour des modes de l’écran…',
    'The screen refused: {}': 'L’écran a refusé : {}',
    'Mode {} added.': 'Mode {} ajouté.',
    'Mode {} was added but GNOME does not list it: the screen or the link refused it.':
        'Mode {} ajouté, mais GNOME ne le propose pas : l’écran ou la liaison l’a refusé.',
    'At most 6 custom resolutions per screen.': 'Au plus 6 résolutions personnalisées par écran.',
    'Mode refused: {}': 'Mode refusé : {}',
    'Keep this display mode?': 'Garder ce mode d’affichage ?',
    'Revert': 'Revenir', 'Keep': 'Garder',
    '{} switches to {}.': '{} passe en {}.',
    'Reverting automatically in {} s.': 'Retour automatique dans {} s.',
    'Display mode saved.': 'Mode d’affichage enregistré.',
    'Previous mode restored.': 'Mode précédent rétabli.',
    'Display error: {}': 'Erreur d’affichage : {}',
    # profiles
    'A profile changes FPS, bitrate, codecs and dual screen in one click, then restarts the service. A personal profile can also remember the screen modes.':
        'Un profil change FPS, débit, codecs et double écran en un clic, puis redémarre le service. Un profil personnel peut aussi retenir les modes des écrans.',
    'Save the current settings as a profile': 'Enregistrer les réglages actuels comme profil',
    'Profile name': 'Nom du profil', 'Include the screen modes': 'Inclure les modes des écrans', 'Save': 'Enregistrer',
    '   (built-in)': '   (intégré)', 'Delete': 'Supprimer',
    'Main {} · {} Mbit/s': 'Principal {} · {} Mbit/s', 'Second {} · {} Mbit/s': 'Second {} · {} Mbit/s',
    'Second screen off': 'Second écran coupé', 'Modes: {}': 'Modes : {}',
    'Invalid or reserved profile name.': 'Nom de profil invalide ou réservé.',
    'Profile “{}” saved.': 'Profil « {} » enregistré.', 'Profile “{}” deleted.': 'Profil « {} » supprimé.',
    'Profile “{}” applied.': 'Profil « {} » appliqué.',
    'Profile “{}”: screen modes changed.': 'Profil « {} » : modes des écrans changés.',
    'Profile modes refused: {}': 'Modes du profil refusés : {}',
    'Gaming': 'Jeu', 'Desktop': 'Bureau', 'Weak connection': 'Connexion faible', 'Single screen': 'Un seul écran',
    # sessions
    'No client connected.': 'Aucun client connecté.', 'Remote client': 'Client distant',
    'Owner': 'Propriétaire', 'Guest': 'Invité', 'connected': 'connecté', 'connecting…': 'connexion…',
    'Disconnect': 'Déconnecter',
    'Parsec client connected': 'Client Parsec connecté', 'Parsec client disconnected': 'Client Parsec déconnecté',
    ' (owner)': ' (propriétaire)',
    # log
    'Filter…': 'Filtrer…', 'Hide repetitive lines': 'Masquer les lignes répétitives', 'Follow': 'Suivre',
    'Refresh': 'Actualiser', 'No lines.': 'Aucune ligne.',
    # settings
    'Host': 'Hôte', 'PC name': 'Nom du PC', 'Allow Parsec guests': 'Autoriser les invités Parsec',
    'Clipboard': 'Presse-papiers',
    'Text only, owner only. Takes effect immediately, no restart.':
        'Texte uniquement, réservé au propriétaire. Changement immédiat, sans redémarrage.',
    'Sync with my client': 'Synchroniser avec mon client',
    'Clipboard updated.': 'Presse-papiers mis à jour.', 'Could not change the clipboard.': 'Impossible de modifier le presse-papiers.',
    'Parsec account': 'Compte Parsec', 'Sign in to make this PC reachable in Parsec.': 'Connecte-toi pour rendre ce PC accessible dans Parsec.',
    'Sign in': 'Se connecter', 'Open the Parsec client': 'Ouvrir le client Parsec',
    'The official Parsec client is not installed.': 'Le client Parsec officiel n’est pas installé.',
    'Password-free actions': 'Actions sans mot de passe',
    'Active: settings, service and custom resolutions work without a password.':
        'Actif : réglages, service et résolutions personnalisées fonctionnent sans mot de passe.',
    'Inactive: each action opens a terminal for your password. A one-time install fixes that.':
        'Inactif : chaque action ouvre un terminal pour ton mot de passe. Une installation unique règle ça.',
    'Install (once)': 'Installer (une seule fois)',
    'Language': 'Langue', 'The window restarts in the chosen language.': 'La fenêtre redémarre dans la langue choisie.',
    # tray
    'Show Open Parsec': 'Afficher Open Parsec', 'Quit': 'Quitter',
    'Start the service': 'Démarrer le service', 'Stop the service': 'Arrêter le service',
}

PORTUGUESE = {
    # window and service
    'Connecting to the service…': 'Conectando ao serviço…',
    'Start': 'Iniciar', 'Stop': 'Parar', 'Restart': 'Reiniciar',
    'Unapplied changes. Applying restarts the service and disconnects the current session.':
        'Alterações não aplicadas. Aplicar reinicia o serviço e desconecta a sessão atual.',
    'Cancel': 'Cancelar', 'Apply': 'Aplicar',
    'Changes discarded.': 'Alterações descartadas.',
    'Applying settings and restarting the service…': 'Aplicando configurações e reiniciando o serviço…',
    'Settings applied, service restarted.': 'Configurações aplicadas, serviço reiniciado.',
    'Could not apply: {}': 'Não foi possível aplicar: {}',
    'Service started.': 'Serviço iniciado.', 'Service stopped.': 'Serviço parado.', 'Service restarted.': 'Serviço reiniciado.',
    'No terminal available for sudo.': 'Nenhum terminal disponível para sudo.',
    'Opened in a terminal: enter your password there.': 'Aberto em um terminal: digite sua senha lá.',
    'Request sent to the host.': 'Solicitação enviada ao host.',
    # pages
    'Dashboard': 'Painel', 'Screens': 'Telas', 'Profiles': 'Perfis', 'Sessions': 'Sessões',
    'Log': 'Log', 'Settings': 'Configurações',
    # dashboard
    'Parsec client': 'Cliente Parsec',
    'Copy invite': 'Copiar convite',
    'Invite copied': 'Convite copiado',
    'Invite copied: {}': 'Convite copiado: {}',
    'Host name copied: {}': 'Nome do host copiado: {}',
    'Online': 'Online',
    'Main screen': 'Tela principal', 'Second screen': 'Segunda tela',
    'Screen mode: {}': 'Modo da tela: {}',
    'Not streamed': 'Não transmitida', 'Streaming off': 'Transmissão desligada',
    'Target: {}  ·  {} Mbit/s max.  ·  {}': 'Alvo: {}  ·  {} Mbit/s máx.  ·  {}',
    'Live performance': 'Desempenho em tempo real',
    'Refreshed every 2 seconds while the window is open.': 'Atualizado a cada 2 segundos enquanto a janela estiver aberta.',
    'Encoder load': 'Uso do encoder', 'NVENC load': 'Uso NVENC', 'Encoding': 'Codificação', 'Network latency': 'Latência de rede',
    'Encoder latency': 'Latência do encoder', 'Encoded streams': 'Fluxos codificados',
    'Sent: {}': 'Enviado: {}',
    'Native': 'Nativo', 'Native ({} Hz)': 'Nativo ({} Hz)',
    # live state
    'Online  ·  {} session(s)': 'Online  ·  {} sessão(ões)',
    'Online  ·  waiting for a client': 'Online  ·  aguardando cliente',
    'Service stopped or unreachable': 'Serviço parado ou inacessível',
    'Offline': 'Offline', 'Waiting': 'Aguardando', 'Connecting…': 'Conectando…',
    'Clipboard: {}': 'Área de transferência: {}',
    'active with the owner': 'ativa com o dono', 'ready': 'pronta', 'inactive': 'inativa',
    '  ·  dual screen': '  ·  tela dupla',
    # screens
    'Mode of each screen, and the FPS, bitrate and codec of each stream. A stream never goes above its screen’s refresh rate.':
        'Modo de cada tela, e FPS, bitrate e codec de cada transmissão. Um fluxo nunca ultrapassa a taxa da tela.',
    'Reload screens': 'Recarregar telas',
    'Screens unreadable: {}': 'Não foi possível ler as telas: {}',
    'not detected': 'não detectada',
    'Stream this screen': 'Transmitir esta tela',
    '   (current)': '   (atual)',
    'Switch mode': 'Trocar modo',
    'Screen mode': 'Modo da tela',
    'Applied right away on this PC, with 15 s to confirm. ★ = recommended mode.':
        'Aplicado imediatamente neste PC, com 15 s para confirmar. ★ = modo recomendado.',
    'Stream FPS': 'FPS do fluxo',
    'Above {} Hz the stream stays capped at {} FPS.': 'Acima de {} Hz o fluxo fica limitado a {} FPS.',
    'Max bitrate (Mbit/s)': 'Bitrate máximo (Mbit/s)',
    'Codec': 'Codec',
    'H.264  (most compatible)': 'H.264  (mais compatível)',
    'HEVC / H.265  (better picture at the same bitrate)': 'HEVC / H.265  (melhor imagem no mesmo bitrate)',
    'Falls back to H.264 if the Parsec client cannot decode HEVC.':
        'Volta para H.264 se o cliente Parsec não decodificar HEVC.',
    'Falls back to H.264 if the Parsec client does not offer HEVC for this screen. Experimental.':
        'Volta para H.264 se o cliente Parsec não oferecer HEVC para esta tela. Experimental.',
    'Custom resolutions': 'Resoluções personalizadas',
    'Width': 'Largura', 'Height': 'Altura', 'Hz': 'Hz',
    'Add and try': 'Adicionar e testar',
    'Remove': 'Remover',
    'Restore my custom resolutions': 'Restaurar minhas resoluções',
    'None yet.': 'Nenhuma ainda.',
    'Keep this display mode?': 'Manter este modo de vídeo?',
    'Revert': 'Reverter', 'Keep': 'Manter',
    '{} switches to {}.': '{} mudando para {}.',
    'Reverting automatically in {} s.': 'Revertendo automaticamente em {} s.',
    'Display mode saved.': 'Modo de vídeo salvo.',
    'Previous mode restored.': 'Modo anterior restaurado.',
    'Display error: {}': 'Erro de vídeo: {}',
    # profiles
    'A profile changes FPS, bitrate, codecs and dual screen in one click, then restarts the service. A personal profile can also remember the screen modes.':
        'Um perfil altera FPS, bitrate, codecs e tela dupla em um clique, e reinicia o serviço.',
    'Save the current settings as a profile': 'Salvar configurações atuais como perfil',
    'Profile name': 'Nome do perfil', 'Include the screen modes': 'Incluir modos das telas', 'Save': 'Salvar',
    '   (built-in)': '   (integrado)', 'Delete': 'Excluir',
    'Second screen off': 'Segunda tela desligada',
    'Gaming': 'Jogos', 'Desktop': 'Desktop', 'Weak connection': 'Conexão fraca', 'Single screen': 'Tela única',
    # sessions
    'No client connected.': 'Nenhum cliente conectado.', 'Remote client': 'Cliente remoto',
    'Connected clients': 'Clientes conectados',
    'Friends': 'Amigos',
    'Default and per-friend permissions (Keyboard, Mouse, Gamepad). API sync with the daemon will be connected next.':
        'Permissões padrão e por amigo (Teclado, Mouse, Gamepad). A sincronização com a API/daemon será conectada no próximo passo.',
    'Default guest permissions': 'Permissões padrão de convidados',
    'Applied to connected guests until per-friend sync is enabled.':
        'Aplicadas aos convidados conectados enquanto a sincronização por amigo não é ativada.',
    'Keyboard': 'Teclado', 'Mouse': 'Mouse', 'Gamepad': 'Controle (Gamepad)',
    'Permissions saved.': 'Permissões salvas.',
    'Friends list': 'Lista de amigos',
    'No friends loaded yet. In the next step, openparsec-apply will fetch your Parsec friends list here.':
        'Nenhum amigo carregado ainda. No próximo passo, o openparsec-apply buscará sua lista da Parsec aqui.',
    'Manage default and per-client permissions (Keyboard, Mouse, Gamepad). Clients appear here automatically after connecting.':
        'Gerencie as permissões padrão e por cliente (Teclado, Mouse, Controle). Os clientes aparecem aqui automaticamente ao conectar.',
    'Applied to connected guests unless overridden below.':
        'Aplicadas aos convidados conectados, a menos que sejam personalizadas abaixo.',
    'Known clients': 'Clientes conhecidos',
    'No guests have connected yet. Anyone who connects to this host will be saved here automatically.':
        'Nenhum convidado conectou ainda. Quem conectar neste host será salvo aqui automaticamente.',
    'Client removed.': 'Cliente removido.',
    'Connection request': 'Pedido de conexão',
    'Always accept': 'Sempre aceitar', 'Join automatically': 'Entrar automaticamente',
    'Permissions not applied: {}': 'Permissões não aplicadas: {}',
    'Anti-echo mode': 'Modo anti-eco', 'Program name': 'Nome do programa', 'Add': 'Adicionar',
    'Apps switched on below stay in your headphones and are not sent to Parsec. An app appears here while it plays sound.':
        'Os apps ligados abaixo ficam só no seu fone e não vão para o Parsec. Um app aparece aqui enquanto toca som.',
    'Accept': 'Aceitar', 'Decline': 'Recusar',
    'Connection accepted.': 'Conexão aceita.',
    'Connection declined.': 'Conexão recusada.',
    'Owner': 'Proprietário', 'Guest': 'Convidado', 'connected': 'conectado', 'connecting…': 'conectando…',
    'Disconnect': 'Desconectar',
    'Parsec client connected': 'Cliente Parsec conectado', 'Parsec client disconnected': 'Cliente Parsec desconectado',
    ' (owner)': ' (proprietário)',
    # log
    'Filter…': 'Filtrar…', 'Hide repetitive lines': 'Ocultar linhas repetitivas', 'Follow': 'Acompanhar',
    'Refresh': 'Atualizar', 'No lines.': 'Nenhuma linha.',
    # settings
    'Host': 'Host', 'PC name': 'Nome do PC', 'Allow Parsec guests': 'Permitir convidados Parsec',
    'Primary display': 'Monitor principal',
    'Automatic (top-left display)': 'Automático (monitor em 0,0)',
    'Clipboard': 'Área de transferência',
    'Text only, owner only. Takes effect immediately, no restart.':
        'Apenas texto, apenas proprietário. Efeito imediato, sem reiniciar.',
    'Sync with my client': 'Sincronizar com meu cliente',
    'Clipboard updated.': 'Área de transferência atualizada.', 'Could not change the clipboard.': 'Não foi possível alterar a área de transferência.',
    'Anti-echo mode (Discord)': 'Modo Anti-Eco (Discord)',
    'Creates a virtual sink so Discord stays only in your headphones while games go to Parsec.':
        'Cria uma saída virtual para o Discord ficar só no seu fone enquanto os jogos vão para o Parsec.',
    'Enable virtual audio sink': 'Ativar saída de áudio virtual',
    'Virtual audio sink enabled.': 'Saída de áudio virtual ativada.',
    'Virtual audio sink disabled.': 'Saída de áudio virtual desativada.',
    'Could not update audio sink: {}': 'Não foi possível atualizar a saída de áudio: {}',
    'Parsec account': 'Conta Parsec', 'Sign in to make this PC reachable in Parsec.': 'Entre na conta para tornar este PC acessível no Parsec.',
    'Sign in': 'Entrar', 'Open the Parsec client': 'Abrir cliente Parsec',
    'The official Parsec client is not installed.': 'O cliente oficial Parsec não está instalado.',
    'Password-free actions': 'Ações sem senha',
    'Active: settings, service and custom resolutions work without a password.':
        'Ativo: configurações, serviço e resoluções funcionam sem senha.',
    'Inactive: each action opens a terminal for your password. A one-time install fixes that.':
        'Inativo: cada ação abre um terminal pedindo senha.',
    'Language': 'Idioma', 'The window restarts in the chosen language.': 'A janela reinicia no idioma escolhido.',
    # tray
    'Show Open Parsec': 'Mostrar Open Parsec', 'Quit': 'Sair',
    'Start the service': 'Iniciar serviço', 'Stop the service': 'Parar serviço',
}
