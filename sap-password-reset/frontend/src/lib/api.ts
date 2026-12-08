import type {
  IdentifyResponse,
  ResendResponse,
  VerifyResponse,
} from "./types";

const BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/+$/, "");

interface ErrorDetail {
  code?: string;
  message?: string;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, detail: ErrorDetail) {
    super(detail.message ?? "Something went wrong. Please try again.");
    this.name = "ApiError";
    this.status = status;
    this.code = detail.code ?? "unknown";
  }
}

function parseDetail(data: unknown): ErrorDetail {
  if (typeof data !== "object" || data === null) {
    return {};
  }
  const detail = (data as { detail?: unknown }).detail;
  if (typeof detail === "string") {
    return { message: detail };
  }
  if (typeof detail === "object" && detail !== null) {
    return detail as ErrorDetail;
  }
  return {};
}

async function request<T>(path: string, body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${BASE_URL}/api/v1${path}`, {
      method: body === undefined ? "GET" : "POST",
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
      credentials: "omit",
      cache: "no-store",
    });
  } catch {
    throw new ApiError(0, {
      code: "network",
      message: "Cannot reach the service. Check your connection and try again.",
    });
  }

  const text = await response.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }

  if (!response.ok) {
    throw new ApiError(response.status, parseDetail(data));
  }
  return data as T;
}

export function identify(payload: {
  client: string;
  user_id: string;
}): Promise<IdentifyResponse> {
  return request<IdentifyResponse>("/challenges", payload);
}

export function resendOtp(challengeId: string): Promise<ResendResponse> {
  return request<ResendResponse>(`/challenges/${challengeId}/resend`, {});
}

export function verifyOtp(
  challengeId: string,
  otp: string,
): Promise<VerifyResponse> {
  return request<VerifyResponse>(`/challenges/${challengeId}/verify`, { otp });
}
