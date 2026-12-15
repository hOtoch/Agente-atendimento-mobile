import { Suspense } from "react"

import { LoginForm } from "@/features/auth/login-form"

export default function Page() {
  return (
    // o fallback já nasce preto para a tela não piscar clara antes do formulário
    <Suspense fallback={<main className="dark min-h-screen bg-background" />}>
      <LoginForm />
    </Suspense>
  )
}
