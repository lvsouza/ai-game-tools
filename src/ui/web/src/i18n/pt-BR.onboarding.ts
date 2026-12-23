/**
 * Strings of the onboarding modal. Keys are the canonical English strings used
 * by the onboarding components; missing entries fall back to English.
 */
export const PT_BR_ONBOARDING: Record<string, string> = {
  // Welcome
  "Your creative studio runs on your machine: speech, music, images, 3D and animation, with no cloud.":
    "Seu estúdio criativo roda na sua máquina: fala, música, imagens, 3D e animação, sem nuvem.",
  "Everything runs locally": "Tudo roda localmente",
  "Models and results stay on this machine.": "Modelos e resultados ficam nesta máquina.",
  "One workspace for every tool": "Um workspace para todas as ferramentas",
  "{count} tools share the same queue, files and history.":
    "{count} ferramentas compartilham a mesma fila, arquivos e histórico.",
  "Made for your hardware": "Feito para o seu hardware",
  "The next step checks what your machine can run.":
    "O próximo passo verifica o que sua máquina pode rodar.",
  "Choose the language you prefer. You can change it later in Settings → General.":
    "Escolha o idioma que preferir. Você pode mudar depois em Configurações → Geral.",

  // Hardware
  "Your hardware": "Seu hardware",
  "We checked this machine so you know which tools run here before downloading anything.":
    "Verificamos esta máquina para você saber o que roda aqui antes de baixar qualquer coisa.",
  "Checking your machine…": "Verificando sua máquina…",
  "Unknown processor": "Processador desconhecido",
  "No GPU detected": "Nenhuma GPU detectada",
  "Graphics card": "Placa de vídeo",
  "{free} free of {total}": "{free} livres de {total}",
  "Compatibility": "Compatibilidade",
  "GPU tools use ROCm, CUDA or Vulkan. CPU tools run anywhere; 8 GB cards use the low-VRAM profiles.":
    "Ferramentas GPU usam ROCm, CUDA ou Vulkan. Ferramentas CPU rodam em qualquer lugar; placas de 8 GB usam os perfis de baixa VRAM.",
  "{count} need a GPU": "{count} precisam de GPU",
  "{count} may be limited": "{count} podem ficar limitadas",
  "No GPU detected: GPU tools will be unavailable, but CPU tools still work.":
    "Nenhuma GPU detectada: ferramentas GPU ficarão indisponíveis, mas as de CPU continuam funcionando.",
  "Your GPU may be too small for some tools; they can still run with the low-VRAM profile.":
    "Sua GPU pode ser pequena para algumas ferramentas; elas ainda podem rodar com o perfil de baixa VRAM.",
  "NVIDIA support is best effort for some tools.":
    "O suporte a NVIDIA é best effort em algumas ferramentas.",
  "Little disk space left: large downloads may not fit.":
    "Pouco espaço em disco: downloads grandes podem não caber.",
  "Your GPU is ready for the GPU tools.": "Sua GPU está pronta para as ferramentas GPU.",
  "Could not read the hardware information.":
    "Não foi possível ler as informações de hardware.",

  // Tool cards
  "Runs in your browser": "Roda no seu navegador",
  "Needs a GPU": "Precisa de GPU",
  "Limited on this machine": "Limitada nesta máquina",
  "Runs on CPU": "Roda em CPU",
  "Token required": "Token necessário",
  "Shared models": "Modelos compartilhados",
  "Works best with {size} GB of VRAM.": "Funciona melhor com {size} GB de VRAM.",
  "Works best with {size} GB of RAM.": "Funciona melhor com {size} GB de RAM.",
  "NVIDIA support is best effort for this tool.":
    "O suporte a NVIDIA é best effort nesta ferramenta.",
  "Runs in your browser. No download needed.": "Roda no seu navegador. Sem download.",
  "{count} waiting in the queue": "{count} na fila de espera",
  "Downloads are disabled in this environment.": "Downloads desativados neste ambiente.",
  "This tool needs a GPU.": "Esta ferramenta precisa de GPU.",
  "Download {size}": "Baixar {size}",

  // Tools slide
  "Choose your tools": "Escolha suas ferramentas",
  "Install only what you need. Downloads run in parallel and continue in the background.":
    "Instale só o que precisar. Os downloads rodam em paralelo e continuam em segundo plano.",
  "{count} installed": "{count} instaladas",
  "{count} downloading": "{count} baixando",
  "{size} to download": "{size} para baixar",
  "{size} free on disk": "{size} livres em disco",
  "Not enough disk space for everything you selected.":
    "Espaço em disco insuficiente para tudo que você selecionou.",

  // Ready slide
  "You're all set": "Tudo pronto",
  "Your studio is ready. Downloads keep running in the background while you explore.":
    "Seu estúdio está pronto. Os downloads continuam em segundo plano enquanto você explora.",
  "tools installed": "ferramentas instaladas",
  "downloads in progress": "downloads em andamento",
  "free on disk": "livres em disco",
  "Tip: downloads also appear in the queue at the top right.":
    "Dica: os downloads também aparecem na fila no canto superior direito.",

  // Shell
  Onboarding: "Boas-vindas",
  "Step {current} of {total}": "Passo {current} de {total}",
  "Close onboarding": "Fechar boas-vindas",
  "Get started": "Começar",
  "Enter workspace": "Entrar no workspace",
  Continue: "Continuar",
  Skip: "Pular",
  Back: "Voltar",

  // Settings
  "Welcome tour": "Tour de boas-vindas",
  "Replay the onboarding with the language picker, hardware check and tool downloads.":
    "Reveja as boas-vindas com seleção de idioma, checagem de hardware e downloads de ferramentas.",
  "Show onboarding again": "Mostrar boas-vindas novamente",
};
