import { ProfileSkeleton } from '../shared/Skeletons'
import { profilePath } from './accountApi'
import { useResource } from '../shared/useResource'
import { WorkspaceIcon as Icon } from '../shared/WorkspaceIcon'
import { roles, type Account } from './accountTypes'

const dateFormat = new Intl.DateTimeFormat('ru', {
  day: 'numeric',
  month: 'long',
  year: 'numeric',
  timeZone: 'UTC',
})

type AccountProfile = {
  fullName: string
  studentNumber?: string
  birthDate?: string
  birthPlace?: string
  citizenship?: string
  phone?: string
  email?: string
  groupName?: string
  course?: number
  faculty?: string
  specialty?: string
  studyForm?: string
  educationLevel?: string
}

export default function ProfilePage({ account, onBack }: { account: Account; onBack: () => void }) {
  const { value: profile, error } = useResource<AccountProfile>(profilePath, 'profile')

  return (
    <main className="management people-page personal-profile">
      <button className="back-button profile-back" onClick={onBack}>
        Назад
      </button>
      <h1>Мой профиль</h1>
      <ProfileIdentity account={account} profile={profile} />
      {error && <p role="alert">{error}</p>}
      {!profile && !error && <ProfileSkeleton student={account.role === 'Student'} />}
      {profile && <ProfileDetails account={account} profile={profile} />}
    </main>
  )
}

function ProfileIdentity({ account, profile }: { account: Account; profile?: AccountProfile }) {
  const subtitle = [
    roles[account.role] + ' Волгатеха',
    profile?.groupName,
    profile?.course ? profile.course + ' курс' : undefined,
  ].filter(Boolean)

  return (
    <header className="profile-identity">
      <span className="avatar" aria-hidden="true">
        {account.initials.toUpperCase()}
      </span>
      <div>
        <h2>{profile?.fullName || account.name}</h2>
        <p>{subtitle.join('\u00a0· ')}</p>
      </div>
    </header>
  )
}

function ProfileDetails({ account, profile }: { account: Account; profile: AccountProfile }) {
  return (
    <div className="profile-sections">
      <ProfileSection
        icon="person"
        title="Личные данные"
        rows={[
          ['Логин', account.login],
          ['Студенческий номер', profile.studentNumber],
          ['Дата рождения', profile.birthDate && dateFormat.format(new Date(profile.birthDate))],
          ['Место рождения', profile.birthPlace],
          ['Гражданство', profile.citizenship],
        ]}
      />
      <ProfileSection
        icon="study"
        title="Обучение"
        rows={[
          ['Факультет', profile.faculty],
          ['Специальность', profile.specialty],
          ['Уровень', profile.educationLevel],
          ['Форма обучения', profile.studyForm],
        ]}
      />
      <ProfileSection
        icon="mail"
        title="Контакты"
        rows={[
          ['Телефон', profile.phone],
          ['Электронная почта', profile.email],
        ]}
      />
    </div>
  )
}

type ProfileField = [string, string | number | undefined | null]
type ProfileSectionProps = { icon: 'person' | 'study' | 'mail'; title: string; rows: ProfileField[] }

function ProfileSection({ icon, title, rows }: ProfileSectionProps) {
  const hasProfileValue = ([, value]: ProfileField) => value != null && value !== ''
  const filled = rows.filter(hasProfileValue)
  if (!filled.length) return null

  return (
    <section className={'profile-section ' + icon}>
      <h3>
        <Icon name={icon} />
        {title}
      </h3>
      <dl>
        {filled.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  )
}
