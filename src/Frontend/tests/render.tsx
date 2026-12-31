import { render as renderComponent } from '@testing-library/react'
import type { ReactElement } from 'react'
import { ResourceProvider } from '../src/shared/ResourceProvider'

export function render(component: ReactElement) {
  return renderComponent(component, { wrapper: ResourceProvider })
}
