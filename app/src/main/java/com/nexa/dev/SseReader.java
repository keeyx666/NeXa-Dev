package com.nexa.dev;

import java.io.BufferedReader;
import java.io.IOException;
import java.util.function.BooleanSupplier;
import org.json.JSONArray;
import org.json.JSONObject;

final class SseReader {
    private SseReader() {}
    static void read(BufferedReader reader, GatewayClient.Listener listener, BooleanSupplier cancelled) throws Exception {
        read(reader, listener, cancelled, 0, new int[]{0}, null);
    }

    /**
     * Same reader with an explicit character budget already consumed. A caller
     * that reconnects passes the last known length so a resumed stream can
     * never grow past the storage limit or duplicate earlier text.
     */
    static void read(BufferedReader reader, GatewayClient.Listener listener, BooleanSupplier cancelled,
                     int startChars, int[] consumed) throws Exception {
        read(reader, listener, cancelled, startChars, consumed, null);
    }

    static void read(BufferedReader reader, GatewayClient.Listener listener, BooleanSupplier cancelled,
                     int startChars, int[] consumed, GatewayClient.ToolListener tools) throws Exception {
        String line;
        StringBuilder data=new StringBuilder();
        int chars=startChars;
        while((line=reader.readLine())!=null){
            if(cancelled.getAsBoolean()) throw new IOException("Stream dibatalkan");
            if(line.startsWith("data:")) {
                if(data.length()>0)data.append('\n');
                String value=line.substring(5); if(value.startsWith(" "))value=value.substring(1);
                data.append(value);
                if(data.length()>256000)throw new IOException("Event terlalu besar");
            } else if(line.isEmpty() && data.length()>0){
                String event=data.toString();data.setLength(0);
                if(event.equals("[DONE]")){if(chars==0)throw new IOException("Respons kosong");return;}
                JSONObject obj=new JSONObject(event);
                if(obj.has("error"))throw new IOException("Gateway melaporkan kesalahan stream");
                JSONObject activity=obj.optJSONObject("nexa_tool");
                if(activity!=null){
                    String name=activity.optString("name",""), status=activity.optString("status","");
                    if(tools!=null && !name.isEmpty() && name.length()<=64 && status.length()<=16) tools.tool(name,status);
                    continue;
                }
                JSONArray choices=obj.optJSONArray("choices");
                if(choices==null || choices.length()==0)continue;
                JSONObject delta=choices.getJSONObject(0).optJSONObject("delta");
                if(delta==null || delta.isNull("content"))continue;
                String text=delta.optString("content","");chars+=text.length();
                if(chars>ChatState.MAX_TEXT)throw new IOException("Respons melebihi batas penyimpanan");
                if(!text.isEmpty())listener.delta(text);
                if(consumed.length>0)consumed[0]=chars;
            }
        }
        throw new IOException("Stream terputus sebelum selesai.");
    }
}
