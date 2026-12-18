"use client";

import type { ReactNode } from "react";
import { Provider } from "react-redux";

import { InitialAppPreloader } from "@/shared/components/BrandPreloader";
import { ErrorBoundary } from "@/shared/components/ErrorBoundary";
import { ToastProvider } from "@/shared/components/Toast";
import { ThemeProvider } from "@/shared/theme/ThemeProvider";
import { store } from "@/store";

export function Providers({ children }: { children: ReactNode }) {
  return (
    <Provider store={store}>
      <ThemeProvider>
        <ToastProvider>
          <ErrorBoundary>
            <InitialAppPreloader />
            {children}
          </ErrorBoundary>
        </ToastProvider>
      </ThemeProvider>
    </Provider>
  );
}
