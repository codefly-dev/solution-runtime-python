"use client";

import { useEffect, useState } from "react";
import { Layers, Star, RotateCcw } from "lucide-react";

type List = {
	items: { name: string; role: string; rating: number }[];
	roles: string[];
	total: number;
};

const messages = {
	loading: "Loading candidates…",
	signIn: "Sign in to view candidates.",
	forbidden: "This account cannot view candidates.",
	failed: "Couldn’t load candidates.",
	ready: "",
};

export default function Page() {
	const [role, setRole] = useState("");
	const [minimum, setMinimum] = useState("1");
	const [list, setList] = useState<List>();
	const [status, setStatus] = useState<keyof typeof messages>("loading");
	const [retry, setRetry] = useState(0);

	useEffect(() => {
		const controller = new AbortController();
		async function load() {
			setStatus("loading");
			const response = await fetch("/preview.v1.ShortlistService/ListCandidates", {
				method: "POST",
				headers: {
					"Content-Type": "application/json",
					"Connect-Protocol-Version": "1",
				},
				body: JSON.stringify({ role, minimum: Number(minimum) }),
				signal: controller.signal,
				cache: "no-store",
			});
			if (controller.signal.aborted) return;
			if (response.status === 403) return setStatus("forbidden");
			if (response.status === 401) return setStatus("signIn");
			if (!response.ok) throw Error();
			const result: List = await response.json();
			if (!controller.signal.aborted) {
				// Proto JSON omits empty repeated fields.
				setList({ ...result, items: result.items ?? [] });
				setStatus("ready");
			}
		}
		load().catch(() => {
			if (!controller.signal.aborted) setStatus("failed");
		});
		return () => controller.abort();
	}, [role, minimum, retry]);

	return (
		<>
			<header>
				<Layers aria-hidden size={22} /> Shortlist{" "}
				<small>Python · Connect</small>
			</header>
			<main>
				<p className="label">Hiring / Sample data</p>
				<h1>Candidate shortlist</h1>
				<section>
					<div className="filters">
						<label>
							Role
							<select value={role} onChange={(e) => setRole(e.target.value)}>
								<option value="">All roles</option>
								{list?.roles.map((r) => (
									<option key={r}>{r}</option>
								))}
							</select>
						</label>
						<label>
							Minimum rating
							<select
								value={minimum}
								onChange={(e) => setMinimum(e.target.value)}
							>
								{[1, 2, 3, 4, 5].map((n) => (
									<option key={n} value={n}>
										{n === 1
											? "Any rating"
											: n === 5
												? "5 stars"
												: n + " stars & up"}
									</option>
								))}
							</select>
						</label>
						<button
							disabled={!role && minimum === "1"}
							onClick={() => {
								setRole("");
								setMinimum("1");
							}}
						>
							<RotateCcw size={15} />
							Reset
						</button>
						{status === "ready" && list && (
							<span>
								{list.items.length} of {list.total}
							</span>
						)}
					</div>
					{status !== "ready" ? (
						<p role="status">
							{messages[status]}{" "}
							{status === "signIn" || status === "forbidden" ? (
								window.self !== window.top ? (
									"Use the preview toolbar to sign in, then reload the preview."
								) : (
									<a href="/auth/sign-in?return=%2F">
										{status === "signIn" ? "Sign in" : "Switch account"}
									</a>
								)
							) : status === "failed" ? (
								<button onClick={() => setRetry(retry + 1)}>Retry</button>
							) : null}
						</p>
					) : (
						list &&
						(list.items.length === 0 ? (
							<p role="status">No matches. Try lowering the minimum rating.</p>
						) : (
							<table>
								<thead>
									<tr>
										<th>Candidate</th>
										<th>Role</th>
										<th>Rating</th>
									</tr>
								</thead>
								<tbody>
									{list.items.map((c) => (
										<tr key={c.name}>
											<td>
												<i aria-hidden>
													{c.name.split(" ").map((word) => word[0])}
												</i>
												{c.name}
											</td>
											<td>{c.role}</td>
											<td>
												<div
													aria-label={c.rating + " out of 5 stars"}
													role="img"
												>
													{[1, 2, 3, 4, 5].map((n) => (
														<Star
															aria-hidden
															key={n}
															fill="currentColor"
															size={16}
															color={n <= c.rating ? "#d58a1d" : "#e3e6ee"}
														/>
													))}
												</div>
											</td>
										</tr>
									))}
								</tbody>
							</table>
						))
					)}
				</section>
			</main>
		</>
	);
}
