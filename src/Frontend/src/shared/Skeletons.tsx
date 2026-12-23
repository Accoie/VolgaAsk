import type { WorkspacePage } from '../workspace/WorkspaceNavigation'
import './skeletons.css'

function Lines({ count = 3 }: { count?: number }) {
  return (
    <div className="skeleton-lines" aria-hidden="true">
      {Array.from({ length: count }, (_, index) => (
        <span className="skeleton" key={index} />
      ))}
    </div>
  )
}

export function ListSkeleton({ label, count = 3 }: { label: string; count?: number }) {
  return (
    <div role="status" aria-label={label}>
      {Array.from({ length: count }, (_, index) => (
        <div className="skeleton-row" key={index} aria-hidden="true">
          <Lines count={2} />
          <span className="skeleton skeleton-action" />
        </div>
      ))}
    </div>
  )
}

export function ProfileSkeleton({ student }: { student: boolean }) {
  return (
    <div className="profile-sections" role="status" aria-label="Загрузка профиля">
      <div className="profile-section person">
        <Lines count={5} />
      </div>
      {student && (
        <div className="profile-section study">
          <Lines count={7} />
        </div>
      )}
      <div className="profile-section mail">
        <Lines count={2} />
      </div>
    </div>
  )
}

export function AccountsSkeleton() {
  return (
    <div className="account-list" role="status" aria-label="Загрузка пользователей">
      {Array.from({ length: 5 }, (_, index) => (
        <div key={index} className="account-row" aria-hidden="true">
          <Lines count={2} />
          <span className="skeleton skeleton-control" />
          <span className="skeleton" />
          <span className="skeleton skeleton-control" />
        </div>
      ))}
    </div>
  )
}

export function PreviewSkeleton() {
  return (
    <div className="skeleton-paper" role="status" aria-label="Загрузка предпросмотра">
      <Lines count={2} />
      <Lines count={6} />
      <Lines count={4} />
    </div>
  )
}

export function DetailSkeleton({ editor = false }: { editor?: boolean }) {
  return (
    <div
      className={editor ? 'skeleton-detail editor-layout' : 'skeleton-detail'}
      role="status"
      aria-label={editor ? 'Загрузка редактора' : 'Загрузка заявления'}
    >
      <span className="skeleton skeleton-heading" aria-hidden="true" />
      <div className="skeleton-paper" aria-hidden="true">
        <Lines count={10} />
      </div>
      <div className="skeleton-fields">
        <Lines count={9} />
      </div>
    </div>
  )
}

export function ConversationSkeleton() {
  return (
    <div className="skeleton-messages" role="status" aria-label="Загрузка сообщений">
      <span aria-hidden="true" className="skeleton skeleton-bubble" />
      <Lines count={4} />
      <span aria-hidden="true" className="skeleton skeleton-bubble" />
      <Lines />
    </div>
  )
}

export function HistorySkeleton() {
  return (
    <div className="skeleton-history" role="status" aria-label="Загрузка чатов">
      <Lines count={5} />
    </div>
  )
}

export function SuggestionsSkeleton() {
  return (
    <div className="skeleton-suggestions" role="status" aria-label="Загрузка подсказок">
      <span className="skeleton" aria-hidden="true" />
      <Lines />
    </div>
  )
}

export function WelcomeSkeleton() {
  return (
    <main className="skeleton-welcome" role="status" aria-label="Загрузка рабочего пространства">
      <div aria-hidden="true">
        <div className="skeleton-greeting">
          <Lines count={2} />
          <span className="skeleton" />
        </div>
        <div className="skeleton skeleton-prompt" />
        <SuggestionsSkeleton />
      </div>
    </main>
  )
}

export function PageSkeleton({ page, student }: { page: WorkspacePage; student: boolean }) {
  if (page === 'chat') return <WelcomeSkeleton />
  return (
    <main className="management">
      <span className="skeleton skeleton-heading" aria-hidden="true" />
      {page === 'profile' && <ProfileSkeleton student={student} />}
      {page === 'accounts' && <AccountsSkeleton />}
      {page === 'kb' && <ListSkeleton label="Загрузка документов" />}
      {page === 'applications' && <ListSkeleton label="Загрузка заявлений" />}
    </main>
  )
}
