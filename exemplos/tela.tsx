import React from "react";
export function Tela(props: any) {
  return <div dangerouslySetInnerHTML={{__html: props.html}} />;
}
// @ts-ignore
const x: number = "a";
