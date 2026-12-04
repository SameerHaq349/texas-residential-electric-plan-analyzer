import "@testing-library/jest-dom/vitest";

import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

// Take each test's page down before the next one renders its own.
afterEach(cleanup);
