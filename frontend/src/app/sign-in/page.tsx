"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { LoaderCircle } from "lucide-react";

import { Notice } from "@/components/notice";
import { SiteHeader } from "@/components/site-header";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { errorMessage, signIn, signUp, startDemo } from "@/lib/api";
import { saveSession, useSession } from "@/lib/session";

const PASSWORD_MIN_LENGTH = 8;
const DEFAULT_NEXT = "/intake";

type Mode = "sign-in" | "sign-up";

/** Only paths inside this app are followed, never a full address from the query string. */
function safeNext(value: string | null): string {
  return value && value.startsWith("/") && !value.startsWith("//") ? value : DEFAULT_NEXT;
}

function SignInForm() {
  const router = useRouter();
  const next = safeNext(useSearchParams().get("next"));
  const state = useSession();
  const [mode, setMode] = useState<Mode>("sign-in");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [isBusy, setIsBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (state.status === "signed-in") router.replace(next);
  }, [state.status, next, router]);

  const isSignUp = mode === "sign-up";

  async function tryDemo() {
    if (isBusy) return;
    setIsBusy(true);
    setError(null);
    try {
      saveSession(await startDemo());
    } catch (caught: unknown) {
      setError(errorMessage(caught));
    } finally {
      setIsBusy(false);
    }
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (isBusy) return;
    if (isSignUp && password.length < PASSWORD_MIN_LENGTH) {
      setError(`Use a password of at least ${PASSWORD_MIN_LENGTH} characters.`);
      return;
    }
    setIsBusy(true);
    setError(null);
    try {
      const session = await (isSignUp ? signUp : signIn)(email.trim(), password);
      // Clear the form before leaving. This page can be kept in memory and shown again after
      // sign-out; without this it came back with the button still busy and the fields locked.
      setPassword("");
      saveSession(session);
    } catch (caught: unknown) {
      setError(errorMessage(caught));
    } finally {
      setIsBusy(false);
    }
  }

  return (
    <div className="w-full max-w-sm">
      <h1 className="text-2xl font-semibold tracking-tight">
        {isSignUp ? "Create your account" : "Sign in"}
      </h1>
      <p className="mt-1 text-sm text-muted-foreground">
        {isSignUp
          ? "Each account has its own orders. Nobody else can see them."
          : "Sign in to see and work on your own orders."}
      </p>

      <form onSubmit={submit} className="mt-6 space-y-4" noValidate>
        <div className="space-y-2">
          <Label htmlFor="email">Email</Label>
          <Input
            id="email"
            type="email"
            autoComplete="email"
            required
            value={email}
            disabled={isBusy}
            onChange={(event) => setEmail(event.target.value)}
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="password">Password</Label>
          <Input
            id="password"
            type="password"
            autoComplete={isSignUp ? "new-password" : "current-password"}
            required
            minLength={isSignUp ? PASSWORD_MIN_LENGTH : undefined}
            value={password}
            disabled={isBusy}
            aria-describedby={isSignUp ? "password-hint" : undefined}
            onChange={(event) => setPassword(event.target.value)}
          />
          {isSignUp ? (
            <p id="password-hint" className="text-xs text-muted-foreground">
              At least {PASSWORD_MIN_LENGTH} characters.
            </p>
          ) : null}
        </div>

        {error ? <Notice tone="error">{error}</Notice> : null}

        <Button type="submit" size="lg" className="w-full" disabled={isBusy || !email || !password}>
          {isBusy ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          {isSignUp ? "Create account" : "Sign in"}
        </Button>
      </form>

      <div className="mt-4 border-t pt-4">
        <Button
          key="demo"
          type="button"
          variant="outline"
          size="lg"
          className="w-full"
          disabled={isBusy}
          onClick={tryDemo}
        >
          Try the demo without an account
        </Button>
        <p className="mt-2 text-xs text-muted-foreground">
          You get a new demo user with an empty order list. Its orders are lost when you sign out.
        </p>
      </div>

      <p className="mt-4 text-sm text-muted-foreground">
        {isSignUp ? "Already have an account?" : "New here?"}{" "}
        <button
          type="button"
          className="rounded font-medium text-primary underline-offset-4 outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
          disabled={isBusy}
          onClick={() => {
            setMode(isSignUp ? "sign-in" : "sign-up");
            setError(null);
          }}
        >
          {isSignUp ? "Sign in" : "Create an account"}
        </button>
      </p>
    </div>
  );
}

export default function SignInPage() {
  return (
    <>
      <SiteHeader />
      <main className="mx-auto flex w-full max-w-6xl flex-1 px-4 py-12 sm:px-6">
        <Suspense fallback={null}>
          <SignInForm />
        </Suspense>
      </main>
    </>
  );
}
