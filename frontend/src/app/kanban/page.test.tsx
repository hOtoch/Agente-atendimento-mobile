import { render } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import Page from "./page"

const mocks = vi.hoisted(() => ({ replace: vi.fn() }))

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: mocks.replace }),
}))

beforeEach(() => mocks.replace.mockReset())

describe("/kanban", () => {
  it("leva para /conversas?visao=quadro", () => {
    render(<Page />)
    expect(mocks.replace).toHaveBeenCalledWith("/conversas?visao=quadro")
    expect(mocks.replace).toHaveBeenCalledTimes(1)
  })
})
