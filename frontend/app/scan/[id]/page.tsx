import Workspace from "../../review-workspace";
export default async function Page({params}:{params:Promise<{id:string}>}){return <Workspace savedId={(await params).id}/>;}
