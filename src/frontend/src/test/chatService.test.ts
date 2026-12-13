import { beforeEach, describe, expect, it, vi } from "vitest";

import { summarizeText } from "../services/api";
import { sendChatMessage } from "../services/chatService";

vi.mock("../services/api", () => ({
  summarizeText: vi.fn(),
}));

const mockedSummarizeText = vi.mocked(summarizeText);

describe("sendChatMessage", () => {
  beforeEach(() => {
    mockedSummarizeText.mockReset();
  });

  it("uses the API error detail instead of Axios's generic status message", async () => {
    mockedSummarizeText.mockRejectedValue({
      isAxiosError: true,
      response: {
        data: {
          detail: "LLM service is not configured. Set LLM_API_KEY.",
        },
      },
    });

    await expect(sendChatMessage("A valid ticket description.")).rejects.toThrow(
      "LLM service is not configured. Set LLM_API_KEY.",
    );
  });
});
