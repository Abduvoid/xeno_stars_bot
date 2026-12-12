"use client";
import { useEffect } from "react";
import { isLite } from "@/services/device";

/** Falling snow over the whole app. Never catches taps; marks weak phones so CSS can calm down. */
export function Snow() {
  useEffect(() => { if (isLite()) document.documentElement.dataset.lite = ""; }, []);
  return <><div aria-hidden className="snowfall snowfall-far" /><div aria-hidden className="snowfall snowfall-near" /></>;
}
