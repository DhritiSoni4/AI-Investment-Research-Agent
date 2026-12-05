import type { ResearchSessionDetail } from "@/lib/api";

/**
 * A recorded session shown by "View sample report" so the UI can be demoed without the API.
 * Replaced with a captured session (see backend/scripts/capture_sample.py); null hides the button.
 */
export const SAMPLE_SESSION: ResearchSessionDetail | null = null;
