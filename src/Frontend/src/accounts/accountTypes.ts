export type Role = 'Student' | 'Employee' | 'Admin'
export type Account = { id: string; login: string; name: string; initials: string; role: Role; isActive: boolean }
export const roles: Record<Role, string> = { Student: 'Студент', Employee: 'Сотрудник', Admin: 'Администратор' }
