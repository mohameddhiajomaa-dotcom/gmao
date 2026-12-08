import { Outlet } from "@tanstack/react-router";
import { CommandPalette } from "@/features/search/CommandPalette";
import { ModuleNav } from "./ModuleNav";
import { Sidebar } from "./Sidebar";
import { Topbar } from "./Topbar";

export function AppShell() {
  return (
    <div className="flex min-h-svh flex-col">
      <Topbar />
      <div className="flex flex-1">
        <Sidebar />
        <main className="min-w-0 flex-1 overflow-x-auto bg-muted/60 p-6">
          <ModuleNav />
          <Outlet />
        </main>
      </div>
      <CommandPalette />
    </div>
  );
}
