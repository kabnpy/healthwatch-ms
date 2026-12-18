import {
  Download,
  ExternalLink,
  Loader2,
  Printer,
  RefreshCw,
  X,
} from "lucide-react"
import {
  type RefObject,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
} from "react"
import { Button } from "@/components/ui/button"
import { useDocumentHtmlPreview } from "@/hooks/useDocumentJobs"

export interface CanonicalDocumentViewerHandle {
  print: () => void
}

interface CanonicalDocumentViewerProps {
  resourceType:
    | "risk_note"
    | "invoice"
    | "statement"
    | "quotation"
    | "invitation"
    | "credit_note"
    | "settlement_confirmation"
  resourceId?: string
  draftSnapshot?: Record<string, any>
  title?: string
  className?: string
  hideToolbar?: boolean
  viewerRef?: RefObject<CanonicalDocumentViewerHandle | null>
  onDownloadPdf?: () => void
  isDownloadingPdf?: boolean
  onClose?: () => void
}

export function CanonicalDocumentViewer({
  resourceType,
  resourceId,
  draftSnapshot,
  title = "Authoritative Document",
  className = "",
  hideToolbar = false,
  viewerRef,
  onDownloadPdf,
  isDownloadingPdf = false,
  onClose,
}: CanonicalDocumentViewerProps) {
  const iframeRef = useRef<HTMLIFrameElement>(null)
  const [iframeHeight, setIframeHeight] = useState<number | null>(null)
  const {
    data: htmlContent = "",
    isLoading,
    isFetching,
    error: queryError,
    refetch,
  } = useDocumentHtmlPreview({
    resourceType,
    resourceId,
    draftSnapshot,
  })

  useEffect(() => {
    if (htmlContent !== undefined) {
      setIframeHeight(null)
    }
  }, [htmlContent])

  const error = queryError
    ? queryError instanceof Error
      ? queryError.message
      : "Failed to render document preview"
    : null

  const handleRefresh = () => {
    setIframeHeight(null)
    void refetch()
  }

  const handlePrint = () => {
    if (iframeRef.current?.contentWindow) {
      iframeRef.current.contentWindow.focus()
      iframeRef.current.contentWindow.print()
    }
  }

  useImperativeHandle(viewerRef, () => ({
    print: handlePrint,
  }))

  const handleOpenNewTab = () => {
    const blob = new Blob([htmlContent], { type: "text/html" })
    const url = URL.createObjectURL(blob)
    window.open(url, "_blank")
  }

  const handleIframeLoad = () => {
    const doc = iframeRef.current?.contentDocument
    if (!doc) return
    const scrollHeight =
      doc.documentElement?.scrollHeight ?? doc.body?.scrollHeight
    if (scrollHeight && scrollHeight > 0) {
      setIframeHeight(scrollHeight)
    }
  }

  return (
    <div
      className={`flex flex-col h-full bg-muted/40 rounded-lg overflow-hidden border ${className}`}
    >
      {/* Control Header Bar */}
      {!hideToolbar && (
        <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 bg-card text-foreground border-b text-xs">
          <div className="flex flex-wrap items-center gap-2 min-w-0">
            <span className="font-bold text-foreground truncate">{title}</span>
            <span className="text-[10px] font-mono uppercase bg-muted text-muted-foreground px-2 py-0.5 rounded whitespace-nowrap">
              Canonical Print Engine (A4)
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <Button
              size="sm"
              variant="ghost"
              onClick={handleRefresh}
              disabled={isFetching}
              className="h-7 text-xs px-2 gap-1 cursor-pointer"
              title="Refresh preview"
            >
              <RefreshCw
                className={`size-3 ${isFetching ? "animate-spin" : ""}`}
              />
              Refresh
            </Button>
            <Button
              size="sm"
              variant="outline"
              onClick={handlePrint}
              disabled={isLoading || !htmlContent}
              className="h-7 text-xs px-2.5 gap-1.5 cursor-pointer"
            >
              <Printer className="size-3" />
              Print
            </Button>
            <Button
              size="sm"
              variant="outline"
              onClick={handleOpenNewTab}
              disabled={isLoading || !htmlContent}
              className="h-7 text-xs px-2.5 gap-1.5 cursor-pointer"
            >
              <ExternalLink className="size-3" />
              Pop Out
            </Button>
            {onDownloadPdf && (
              <Button
                size="sm"
                onClick={onDownloadPdf}
                disabled={isDownloadingPdf}
                className="h-7 text-xs px-2.5 gap-1.5 cursor-pointer"
              >
                {isDownloadingPdf ? (
                  <Loader2 className="size-3 animate-spin" />
                ) : (
                  <Download className="size-3" />
                )}
                Official PDF
              </Button>
            )}
            {onClose && (
              <div className="flex items-center pl-1 border-l ml-1">
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={onClose}
                  className="h-7 w-7 p-0 cursor-pointer text-muted-foreground hover:text-foreground"
                  title="Close"
                >
                  <X className="size-4" />
                  <span className="sr-only">Close</span>
                </Button>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Document View Area */}
      <div className="flex-1 p-4 sm:p-6 overflow-auto flex justify-center items-start">
        {isLoading ? (
          <div className="p-16 flex flex-col items-center justify-center gap-3 text-muted-foreground">
            <Loader2 className="size-8 animate-spin text-primary" />
            <span className="text-xs font-mono font-medium">
              Compiling authoritative document layout...
            </span>
          </div>
        ) : error ? (
          <div className="p-8 max-w-md bg-card text-card-foreground border border-destructive/20 rounded-lg text-center space-y-2">
            <p className="text-sm font-bold text-destructive">Preview Error</p>
            <p className="text-xs text-muted-foreground">{error}</p>
            <Button
              size="sm"
              variant="outline"
              onClick={handleRefresh}
              className="mt-2 text-xs"
            >
              Retry
            </Button>
          </div>
        ) : (
          <div className="w-full max-w-[850px] bg-white shadow-xl rounded-sm overflow-hidden border">
            <iframe
              ref={iframeRef}
              srcDoc={htmlContent}
              onLoad={handleIframeLoad}
              style={iframeHeight ? { height: `${iframeHeight}px` } : undefined}
              className="w-full min-h-[950px] border-0"
              title="Canonical Document Schedule"
            />
          </div>
        )}
      </div>
    </div>
  )
}
