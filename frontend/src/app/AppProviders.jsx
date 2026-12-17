import { Provider } from "react-redux";
import { QueryClientProvider } from "@tanstack/react-query";

import { store } from "../store/store";
import { queryClient } from "./queryClient";

import { useSelector } from "react-redux";

function AccountBoundary({ children }) {
  const owner = useSelector(state => state.auth.user?.id ?? "guest");
  return (
    <QueryClientProvider key={owner} client={queryClient}>
      {children}
    </QueryClientProvider>
  );
}

let previousOwner = store.getState().auth.user?.id;
store.subscribe(() => {
  const owner = store.getState().auth.user?.id;
  if (owner !== previousOwner) {
    previousOwner = owner;
    queryClient.clear();
  }
});

function AppProviders({ children }) {
  return (
    <Provider store={store}>
      <AccountBoundary>{children}</AccountBoundary>
    </Provider>
  );
}

export default AppProviders;