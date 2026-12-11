import { useCallback, useState } from "react";
import { useDropzone } from "react-dropzone";
import { Check, FileImage, FileText, LoaderCircle, UploadCloud, X } from "lucide-react";

interface UploadZoneProps {
  onUpload: (files: File[], progress: (value: number) => void) => Promise<void>;
}

export function UploadZone({ onUpload }: UploadZoneProps) {
  const [files, setFiles] = useState<File[]>([]);
  const [progress, setProgress] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [complete, setComplete] = useState(false);
  const busy = progress !== null && progress < 100;

  const startUpload = useCallback(async (selected: File[]) => {
    if (!selected.length) return;
    setFiles(selected);
    setError("");
    setComplete(false);
    setProgress(0);
    try {
      await onUpload(selected, setProgress);
      setComplete(true);
      window.setTimeout(() => {
        setFiles([]);
        setProgress(null);
        setComplete(false);
      }, 1800);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Upload failed.");
      setProgress(null);
    }
  }, [onUpload]);

  const onDrop = useCallback((accepted: File[]) => {
    setError("");
    if (accepted.length > 20) {
      setError("Upload up to 20 files at a time.");
      return;
    }
    void startUpload(accepted);
  }, [startUpload]);

  const { getRootProps, getInputProps, isDragActive, fileRejections, open } = useDropzone({
    onDrop,
    noClick: true,
    disabled: busy,
    maxFiles: 20,
    maxSize: 10 * 1024 * 1024,
    accept: {
      "image/jpeg": [".jpg", ".jpeg"],
      "image/png": [".png"],
      "image/webp": [".webp"],
      "application/pdf": [".pdf"],
    },
  });
  const rejectionMessage = fileRejections.length ? "Use JPG, PNG, WEBP, or PDF files up to 10 MB each." : "";

  return (
    <section
      {...getRootProps()}
      className={`upload-zone ${isDragActive ? "upload-zone-active" : ""} ${files.length ? "upload-zone-filled" : ""}`}
      aria-label="Upload invoices and receipts"
    >
      <input {...getInputProps()} />
      {files.length ? (
        <div className="upload-status">
          <div className={`upload-icon ${complete ? "upload-success" : ""}`}>
            {complete ? <Check size={21} /> : busy ? <LoaderCircle className="spin" size={21} /> : <FileText size={21} />}
          </div>
          <div className="upload-copy">
            <strong>{complete ? "Upload complete" : `Uploading ${files.length} document${files.length > 1 ? "s" : ""}`}</strong>
            <span>{complete ? "Extraction has started in the background." : files.map((file) => file.name).join(", ")}</span>
            {busy && <div className="progress-track"><div className="progress-fill" style={{ width: `${progress}%` }} /></div>}
            {error && <span className="upload-error">{error}</span>}
          </div>
          {!busy && !complete && <button className="icon-button" onClick={(event) => { event.stopPropagation(); setFiles([]); }} aria-label="Clear upload"><X size={16} /></button>}
        </div>
      ) : (
        <>
          <div className="upload-icon"><UploadCloud size={21} /></div>
          <div className="upload-copy">
            <strong>{isDragActive ? "Drop your documents here" : "Drop invoices or receipts to upload"}</strong>
            <span>JPG, PNG, WEBP, or PDF · Up to 20 files · 10 MB each</span>
            {(error || rejectionMessage) && <span className="upload-error">{error || rejectionMessage}</span>}
          </div>
          <button className="button button-outline upload-browse" type="button" onClick={(event) => { event.stopPropagation(); open(); }}>
            <FileImage size={15} /> Browse files
          </button>
        </>
      )}
    </section>
  );
}
