// The status panel (StatusPanel.cs), without lights: it costs little and looks the same everywhere. Three uses: flat shapes with
// the colours of their vertices; the miniatures of the meshes, whose faces are told apart by their slope (screen derivatives:
// the growing meshes need nothing more than their vertices); a sketch's strokes, drawn in one colour.
Shader "OnDemandMesh/StatusPanel"
{
    Properties
    {
        _Color ("Colour", Color) = (1, 1, 1, 1)
        _Sketch ("Sketch", 2D) = "white" {}
        [Enum(Flat, 0, Faces, 1, Strokes, 2)] _Mode ("Mode", Float) = 0
        [HideInInspector] _Src ("Source blend", Float) = 5
        [HideInInspector] _Dst ("Destination blend", Float) = 10
        [HideInInspector] _ZWrite ("Write depth", Float) = 0
    }
    SubShader
    {
        Tags { "RenderPipeline" = "UniversalPipeline" "RenderType" = "Transparent" "Queue" = "Transparent" }
        Pass
        {
            Tags { "LightMode" = "UniversalForward" }
            Blend [_Src] [_Dst]
            ZWrite [_ZWrite]
            Cull Off

            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            #pragma multi_compile_instancing
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"

            TEXTURE2D(_Sketch);
            SAMPLER(sampler_Sketch);

            CBUFFER_START(UnityPerMaterial)
                half4 _Color;
                float4 _Sketch_ST;
                float _Mode, _Src, _Dst, _ZWrite;
            CBUFFER_END

            struct Attributes
            {
                float4 position : POSITION;
                half4 color : COLOR;
                float2 uv : TEXCOORD0;
                UNITY_VERTEX_INPUT_INSTANCE_ID
            };

            struct Varyings
            {
                float4 position : SV_POSITION;
                float3 world : TEXCOORD0;
                float2 uv : TEXCOORD1;
                half4 color : COLOR;
                UNITY_VERTEX_OUTPUT_STEREO
            };

            Varyings Vert(Attributes v)
            {
                Varyings o;
                UNITY_SETUP_INSTANCE_ID(v);
                UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(o);
                o.world = TransformObjectToWorld(v.position.xyz);
                o.position = TransformWorldToHClip(o.world);
                o.uv = v.uv;
                o.color = _Mode < 0.5 ? _Color * v.color : _Color;  // the meshes of the objects have no colours
                return o;
            }

            half4 Frag(Varyings i) : SV_Target
            {
                UNITY_SETUP_STEREO_EYE_INDEX_POST_VERTEX(i);
                half4 c = i.color;
                if (_Mode > 1.5)
                {
                    half grey = SAMPLE_TEXTURE2D(_Sketch, sampler_Sketch, i.uv).g;
                    c.a *= saturate((1 - grey) * 2);  // strokes of a pixel, seen from far: the mipmaps thin them
                }
                else if (_Mode > 0.5)
                {
                    float3 across = cross(ddy(i.world), ddx(i.world));
                    float3 n = across / max(length(across), 1e-12);
                    float3 toEye = normalize(GetCameraPositionWS() - i.world);
                    half facing = abs(dot(n, toEye));
                    c.rgb *= 0.28 + 0.50 * abs(n.y) + 0.26 * facing;
                }
                return c;
            }
            ENDHLSL
        }
    }
}
