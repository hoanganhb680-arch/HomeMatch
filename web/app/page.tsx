import { connection } from "next/server";
import Workspace from "./workspace";

export default async function Home() {
  await connection();
  return <Workspace allowGuest={!process.env.DEMO_USERNAME} initialUsername={process.env.DEMO_USERNAME || "an"} />;
}
