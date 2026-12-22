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

type Profile = {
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

export default function ProfilePage({ account, back }: { account: Account; back: () => void }) {
  const { value: profile, error } = useResource<Profile>(profilePath)

  return (
    <main className="management people-page personal-profile">
      <button className="back-button profile-back" onClick={back}>
        Назад
      </button>
      <h1>Мой профиль</h1>
      <div className="profile-identity">
        <span className="avatar" aria-hidden="true">
          {account.initials.toUpperCase()}
        </span>
        <div>
          <span>{roles[account.role]}</span>
          <h2>{profile?.fullName || account.name}</h2>
          <span>Волгатех</span>
        </div>
      </div>
      {error && <p role="alert">{error}</p>}
      {!profile && !error && <p role="status">Загрузка профиля…</p>}
      {profile && <ProfileDetails account={account} profile={profile} />}
    </main>
  )
}

function ProfileDetails({ account, profile }: { account: Account; profile: Profile }) {
  return (
    <div className="profile-sections">
      <Details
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
      <Details
        icon="study"
        title="Обучение"
        rows={[
          ['Факультет', profile.faculty],
          ['Специальность', profile.specialty],
          ['Уровень', profile.educationLevel],
          ['Форма обучения', profile.studyForm],
        ]}
        highlight={[
          ['Группа', profile.groupName],
          ['Курс', profile.course],
        ]}
      />
      <Details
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

type Field = [string, string | number | undefined | null]
type DetailsProps = { icon: 'person' | 'study' | 'mail'; title: string; rows: Field[]; highlight?: Field[] }

function Details({ icon, title, rows, highlight = [] }: DetailsProps) {
  const hasValue = ([, value]: Field) => value != null && value !== ''
  const filled = rows.filter(hasValue)
  const featured = highlight.filter(hasValue)
  if (!filled.length && !featured.length) return null

  return (
    <section className={'profile-section ' + icon}>
      <h3>
        <Icon name={icon} />
        {title}
      </h3>
      {!!featured.length && (
        <div className="study-summary">
          {featured.map(([label, value]) => (
            <span key={label}>
              {label} <b>{value}</b>
            </span>
          ))}
        </div>
      )}
      {!!filled.length && (
        <dl>
          {filled.map(([label, value]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  )
}
