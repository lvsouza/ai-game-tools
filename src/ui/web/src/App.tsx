import { WorkspaceProvider } from "./state/store";
import { StudioLayout } from "./components/StudioLayout";
import { Viewport } from "./components/Viewport";

export default function App() {
  return (
    <WorkspaceProvider>
      <StudioLayout>
        <Viewport />
      </StudioLayout>
    </WorkspaceProvider>
  );
}
