/**
 * Brazilian Portuguese catalog. Keys are the canonical English strings used in
 * the code; missing entries fall back to English.
 */
import { PT_BR_COMPONENTS } from "./pt-BR.components";
import { PT_BR_ONBOARDING } from "./pt-BR.onboarding";
import { PT_BR_TOOLS } from "./pt-BR.tools";

const BASE: Record<string, string> = {
  // Onboarding
  "Welcome to AIGameTools": "Bem-vindo ao AIGameTools",
  "Choose the interface language. You can change it later in Settings → General.":
    "Escolha o idioma da interface. Você pode mudar depois em Configurações → Geral.",
  "Would you like to use Portuguese (Brazil)?": "Deseja usar português (Brasil)?",
  "Continue in English": "Continuar em inglês",
  "Use Portuguese (Brazil)": "Usar português (Brasil)",
  "Detected from your browser": "Detectado pelo navegador",
  // Settings
  "Language": "Idioma",
  "Interface language": "Idioma da interface",
  "English": "Inglês",
  "Portuguese (Brazil)": "Português (Brasil)",
  // Store
  "Failed to favorite job: {error}": "Falha ao favoritar job: {error}",
  "Cancellation requested.": "Cancelamento solicitado.",
  "Job removed.": "Job removido.",
  "Failed to remove job: {error}": "Falha ao remover job: {error}",
  "Failed to load {field} (HTTP {status})": "falha ao carregar {field} (HTTP {status})",
  "Failed to restore asset parameters: {error}": "Falha ao restaurar parâmetros do asset: {error}",
  // Skeleton kinds and rig labels
  "Humanoid": "humanoide",
  "Quadruped": "quadrúpede",
  "Bird": "ave",
  "Unknown": "desconhecido",
  "All fingers": "Todos os dedos",
  "Thumb + index": "Polegar + indicador",
  "Simplified hand": "Mão simplificada",
  "Single bone": "Osso único",
  "Rig presets unavailable ({status})": "Presets de rig indisponíveis ({status})",
  // Rig/animation engines
  "The preset has no bones.": "O preset não contém ossos.",
  "Bind/skin before exporting.": "Faça o bind/skinning antes de exportar.",
  "Exporter did not return binary GLB.": "Exportador não retornou GLB binário.",
  "Exporter did not return binary GLB": "exportador não retornou binário GLB",
  "Select at least one animation with mapped bones": "selecione ao menos uma animação com ossos mapeados",
  "Source \"{source}\" does not exist in the current animation.": "Origem \"{source}\" não existe na animação atual.",
  "Target \"{target}\" does not exist in the current model.": "Destino \"{target}\" não existe no modelo atual.",
  "Target \"{target}\" is mapped by more than one bone ({sources}).": "Destino \"{target}\" está mapeado por mais de um osso ({sources}).",
  "Loading animation: {filename}…": "Carregando animação: {filename}…",
  "Failed to load the animation: {error}": "Falha ao carregar a animação: {error}",
  "Loading rig: {filename}…": "Carregando rig: {filename}…",
  "Failed to load the rig: {error}": "Falha ao carregar o rig: {error}",
  "Load a rigged model first": "carregue um modelo rigado primeiro",
  "Loading model: {filename}…": "Carregando modelo: {filename}…",
  "No mesh found in the model.": "Nenhuma malha encontrada no modelo.",
  "Failed to load model: {error}": "Falha ao carregar modelo: {error}",
  "Loading preset: {preset}…": "Carregando preset: {preset}…",
  "Failed to load preset: {error}": "Falha ao carregar preset: {error}",
  "Bind/skinning failed: {error}": "Falha no bind/skinning: {error}",
  "Failed to play clip: {error}": "Falha ao reproduzir clipe: {error}",
  "Layout without a preset.": "Layout sem preset.",
  // Job progress
  "Step {step}/{total}": "Passo {step}/{total}",
  "ETA {time}": "Restante {time}",
};

export const PT_BR: Record<string, string> = {
  ...BASE,
  ...PT_BR_TOOLS,
  ...PT_BR_COMPONENTS,
  ...PT_BR_ONBOARDING,
};
