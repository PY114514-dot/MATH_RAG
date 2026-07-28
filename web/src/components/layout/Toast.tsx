import { useAppStore } from '@/store'
import { CheckCircle2, AlertCircle, Info } from 'lucide-react'
import { clsx } from 'clsx'

const ICONS = {
  success: CheckCircle2,
  error: AlertCircle,
  info: Info,
}

const COLORS = {
  success: 'bg-accent-teal/20 text-accent-teal border-accent-teal/40',
  error: 'bg-accent-red/20 text-accent-red border-accent-red/40',
  info: 'bg-accent/20 text-accent border-accent/40',
}

export function Toast() {
  const toast = useAppStore(s => s.toast)
  const clear = useAppStore(s => s.clearToast)
  if (!toast) return null
  const Icon = ICONS[toast.type]
  return (
    <div
      className={clsx(
        'fixed top-4 right-4 z-50 px-4 py-2.5 rounded border backdrop-blur',
        'flex items-center gap-2 shadow-2xl toast-anim',
        COLORS[toast.type],
      )}
      onClick={clear}
    >
      <Icon size={16} />
      <span className="text-sm">{toast.message}</span>
    </div>
  )
}
