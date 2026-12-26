import { createContext, useContext } from "react";

interface DataContextValue {
  /** Increases after each import so pages reload their data. */
  version: number;
  openUpload: () => void;
}

export const DataContext = createContext<DataContextValue>({ version: 0, openUpload: () => {} });
export const useData = () => useContext(DataContext);
