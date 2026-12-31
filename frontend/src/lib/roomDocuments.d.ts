export function downloadBlob(blob: Blob, filename: string): void;
export function downloadTranscript(title: string, body: string, format: 'docx' | 'pdf'): Promise<void>;

