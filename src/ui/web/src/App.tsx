import { WorkspaceProvider } from "./state/store";
import { StudioLayout } from "./components/StudioLayout";
import { Viewport } from "./components/Viewport";
import { ArdySessionBridge } from "./ardy/ArdySessionBridge";

export default function App() {
  return (
    <WorkspaceProvider>
      <StudioLayout>
        <Viewport />
      </StudioLayout>
      <ArdySessionBridge />
    </WorkspaceProvider>
  );
}
