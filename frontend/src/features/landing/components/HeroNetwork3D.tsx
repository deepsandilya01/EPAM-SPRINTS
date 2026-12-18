"use client";

import { useEffect, useRef, useState } from "react";
import { motion, useReducedMotion } from "framer-motion";
import { Layers, Network, Plane, RotateCcw, Ship, Truck } from "lucide-react";
import * as THREE from "three";

import { useTheme } from "@/shared/theme/ThemeProvider";
import { cn } from "@/shared/utils/format";

type NodeRole = "critical" | "high" | "amber" | "recovery" | "neutral";
type SceneStage = "all" | "network" | "ripple" | "recovery";
type TransportMode = "road" | "sea" | "air";

interface NetworkNodeSpec {
  id: string;
  label: string;
  tier: "Supplier" | "Component" | "Product" | "Order";
  pos: [number, number, number];
  role: NodeRole;
  stageOrder: number;
}

interface NetworkEdgeSpec {
  id: string;
  from: string;
  to: string;
  role: "critical" | "high" | "recovery" | "neutral";
  mode?: TransportMode;
  curveArcY: number;
  curveArcZ: number;
}

const NODES: NetworkNodeSpec[] = [
  {
    id: "sup-1",
    label: "Primary Supplier",
    tier: "Supplier",
    pos: [-3.35, 0.92, 0.45],
    role: "critical",
    stageOrder: 0,
  },
  {
    id: "sup-2",
    label: "Alternate Supplier",
    tier: "Supplier",
    pos: [-3.3, -1.0, -0.45],
    role: "recovery",
    stageOrder: 1,
  },
  {
    id: "bom-1",
    label: "Core Component",
    tier: "Component",
    pos: [-1.1, 0.88, -0.25],
    role: "high",
    stageOrder: 2,
  },
  {
    id: "bom-2",
    label: "Secondary Assembly",
    tier: "Component",
    pos: [-1.05, -0.82, 0.5],
    role: "amber",
    stageOrder: 3,
  },
  {
    id: "prd-1",
    label: "Finished Product",
    tier: "Product",
    pos: [1.15, 0.45, 0.3],
    role: "high",
    stageOrder: 4,
  },
  {
    id: "ord-1",
    label: "Priority Order",
    tier: "Order",
    pos: [3.35, 0.88, -0.2],
    role: "amber",
    stageOrder: 5,
  },
  {
    id: "ord-2",
    label: "Express Order",
    tier: "Order",
    pos: [3.35, -0.88, 0.38],
    role: "recovery",
    stageOrder: 6,
  },
];

const EDGES: NetworkEdgeSpec[] = [
  // Road corridor (disruption origin -> component -> finished product)
  {
    id: "road-main",
    from: "sup-1",
    to: "bom-1",
    role: "critical",
    mode: "road",
    curveArcY: 0.36,
    curveArcZ: 0.25,
  },
  {
    id: "road-mid",
    from: "bom-1",
    to: "prd-1",
    role: "high",
    curveArcY: 0.24,
    curveArcZ: -0.28,
  },
  {
    id: "ripple-branch",
    from: "bom-1",
    to: "bom-2",
    role: "high",
    curveArcY: -0.08,
    curveArcZ: 0.32,
  },
  {
    id: "order-main",
    from: "prd-1",
    to: "ord-1",
    role: "high",
    curveArcY: 0.26,
    curveArcZ: 0.16,
  },
  // Elevated Air recovery corridor (alternate supplier -> finished product -> priority order)
  {
    id: "air-recovery",
    from: "sup-2",
    to: "prd-1",
    role: "recovery",
    mode: "air",
    curveArcY: 1.55,
    curveArcZ: -0.75,
  },
  // Maritime Sea recovery corridor (alternate supplier -> assembly -> express order)
  {
    id: "sea-feeder",
    from: "sup-2",
    to: "bom-2",
    role: "recovery",
    mode: "sea",
    curveArcY: -0.45,
    curveArcZ: 0.48,
  },
  {
    id: "sea-main",
    from: "bom-2",
    to: "ord-2",
    role: "recovery",
    curveArcY: -0.42,
    curveArcZ: 0.32,
  },
  {
    id: "order-cross",
    from: "prd-1",
    to: "ord-2",
    role: "neutral",
    curveArcY: -0.22,
    curveArcZ: -0.22,
  },
];

// PDF Section 8 brand & signal accents (Warm Carbon / Champagne Gold / Emerald / Steel Navy)
const ROLE_COLORS: Record<NodeRole, number> = {
  critical: 0xf87171,
  high: 0xff6b35,
  amber: 0xe7b45f,
  recovery: 0x5bc489,
  neutral: 0xa39c93,
};

const VEHICLE_COLORS = {
  ivory: 0xf5f3f1,
  amber: 0xe7b45f,
  goldDeep: 0xf3d49a,
  graphite: 0x141311,
  recovery: 0x5bc489,
};

function createEdgeCurve(
  from: [number, number, number],
  to: [number, number, number],
  arcY: number,
  arcZ: number
): THREE.CatmullRomCurve3 {
  const start = new THREE.Vector3(...from);
  const end = new THREE.Vector3(...to);
  const mid = start.clone().lerp(end, 0.5);
  mid.y += arcY;
  mid.z += arcZ;
  const q1 = start.clone().lerp(mid, 0.52);
  const q2 = mid.clone().lerp(end, 0.48);
  return new THREE.CatmullRomCurve3([start, q1, mid, q2, end]);
}

function createRoadTruckModel(): THREE.Group {
  const truck = new THREE.Group();

  const amberMat = new THREE.MeshStandardMaterial({
    color: VEHICLE_COLORS.amber,
    roughness: 0.28,
    metalness: 0.22,
  });
  const ivoryMat = new THREE.MeshStandardMaterial({
    color: VEHICLE_COLORS.ivory,
    roughness: 0.25,
    metalness: 0.15,
  });
  const darkMat = new THREE.MeshStandardMaterial({
    color: VEHICLE_COLORS.graphite,
    roughness: 0.55,
    metalness: 0.35,
  });

  // Cargo trailer along +Z forward heading
  const trailer = new THREE.Mesh(new THREE.BoxGeometry(0.16, 0.14, 0.34), amberMat);
  trailer.position.set(0, 0.08, -0.06);
  truck.add(trailer);

  // Tractor cab
  const cab = new THREE.Mesh(new THREE.BoxGeometry(0.15, 0.115, 0.13), ivoryMat);
  cab.position.set(0, 0.068, 0.185);
  truck.add(cab);

  // Windshield band
  const glass = new THREE.Mesh(new THREE.BoxGeometry(0.154, 0.04, 0.075), darkMat);
  glass.position.set(0, 0.086, 0.215);
  truck.add(glass);

  // Four wheels
  const wheelGeo = new THREE.CylinderGeometry(0.036, 0.036, 0.03, 12);
  wheelGeo.rotateZ(Math.PI / 2);
  const wheelOffsets: [number, number][] = [
    [-0.08, -0.15],
    [0.08, -0.15],
    [-0.08, 0.17],
    [0.08, 0.17],
  ];
  for (const [wx, wz] of wheelOffsets) {
    const wheel = new THREE.Mesh(wheelGeo, darkMat);
    wheel.position.set(wx, 0.02, wz);
    truck.add(wheel);
  }

  return truck;
}

function createCargoShipModel(): THREE.Group {
  const ship = new THREE.Group();

  const ivoryMat = new THREE.MeshStandardMaterial({
    color: VEHICLE_COLORS.ivory,
    roughness: 0.28,
    metalness: 0.18,
  });
  const amberMat = new THREE.MeshStandardMaterial({
    color: VEHICLE_COLORS.amber,
    roughness: 0.3,
    metalness: 0.2,
  });
  const recoveryMat = new THREE.MeshStandardMaterial({
    color: VEHICLE_COLORS.recovery,
    roughness: 0.3,
    metalness: 0.2,
  });
  const darkMat = new THREE.MeshStandardMaterial({
    color: VEHICLE_COLORS.graphite,
    roughness: 0.5,
    metalness: 0.3,
  });

  // Main hull body
  const hull = new THREE.Mesh(new THREE.BoxGeometry(0.17, 0.08, 0.42), darkMat);
  hull.position.set(0, 0.02, -0.02);
  ship.add(hull);

  // Upper deck rim + tapered bow cone pointing +Z
  const deck = new THREE.Mesh(new THREE.BoxGeometry(0.18, 0.045, 0.4), ivoryMat);
  deck.position.set(0, 0.065, -0.02);
  ship.add(deck);

  const bow = new THREE.Mesh(new THREE.ConeGeometry(0.095, 0.14, 4), ivoryMat);
  bow.rotation.x = Math.PI / 2;
  bow.rotation.y = Math.PI / 4;
  bow.position.set(0, 0.045, 0.24);
  ship.add(bow);

  // Cargo containers + stern bridge
  const containerA = new THREE.Mesh(new THREE.BoxGeometry(0.11, 0.055, 0.1), amberMat);
  containerA.position.set(0, 0.115, 0.08);
  ship.add(containerA);

  const containerB = new THREE.Mesh(new THREE.BoxGeometry(0.11, 0.055, 0.1), recoveryMat);
  containerB.position.set(0, 0.115, -0.04);
  ship.add(containerB);

  const bridge = new THREE.Mesh(new THREE.BoxGeometry(0.12, 0.1, 0.075), ivoryMat);
  bridge.position.set(0, 0.135, -0.15);
  ship.add(bridge);

  return ship;
}

function createAirplaneModel(): THREE.Group {
  const plane = new THREE.Group();

  const ivoryMat = new THREE.MeshStandardMaterial({
    color: VEHICLE_COLORS.ivory,
    roughness: 0.22,
    metalness: 0.28,
  });
  const amberMat = new THREE.MeshStandardMaterial({
    color: VEHICLE_COLORS.amber,
    roughness: 0.25,
    metalness: 0.3,
  });

  // Streamlined fuselage along +Z
  const fuselage = new THREE.Mesh(new THREE.CylinderGeometry(0.036, 0.032, 0.36, 12), ivoryMat);
  fuselage.rotation.x = Math.PI / 2;
  plane.add(fuselage);

  const nose = new THREE.Mesh(new THREE.ConeGeometry(0.036, 0.1, 12), ivoryMat);
  nose.rotation.x = Math.PI / 2;
  nose.position.set(0, 0, 0.23);
  plane.add(nose);

  // Swept wings
  const leftWing = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.015, 0.085), amberMat);
  leftWing.position.set(-0.11, 0, 0.01);
  leftWing.rotation.y = 0.28;
  plane.add(leftWing);

  const rightWing = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.015, 0.085), amberMat);
  rightWing.position.set(0.11, 0, 0.01);
  rightWing.rotation.y = -0.28;
  plane.add(rightWing);

  // Tail fin & horizontal stabilizer
  const tailFin = new THREE.Mesh(new THREE.BoxGeometry(0.016, 0.09, 0.07), amberMat);
  tailFin.position.set(0, 0.055, -0.14);
  tailFin.rotation.x = -0.22;
  plane.add(tailFin);

  const tailPlane = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.012, 0.045), ivoryMat);
  tailPlane.position.set(0, 0.01, -0.15);
  plane.add(tailPlane);

  return plane;
}

function HeroGraphFallback({ isDark }: { isDark: boolean }) {
  const strokeMuted = isDark ? "rgba(235,230,215,0.22)" : "rgba(55,55,45,0.22)";
  const nodeFill = isDark ? "#252B27" : "#FFFFFF";
  const textFill = isDark ? "#C0C4BA" : "#3F413B";

  return (
    <svg
      viewBox="0 0 560 320"
      className="h-full w-full select-none"
      role="img"
      aria-label="Multimodal supply-chain disruption ripple and recovery network diagram"
    >
      {/* Subtle orbital meridian arc */}
      <ellipse
        cx="280"
        cy="160"
        rx="225"
        ry="118"
        fill="none"
        stroke={strokeMuted}
        strokeWidth="1.2"
        strokeDasharray="4 6"
      />

      {/* Air recovery curve */}
      <path
        d="M 88 228 Q 250 28 472 92"
        fill="none"
        stroke="#22C55E"
        strokeWidth="2.4"
        strokeDasharray="5 5"
      />
      {/* Road disruption curve */}
      <path d="M 88 92 Q 160 66 226 98" fill="none" stroke="#EF4444" strokeWidth="3.2" />
      <path d="M 226 98 Q 290 112 346 138" fill="none" stroke="#F97316" strokeWidth="2.8" />
      <path d="M 346 138 Q 412 110 472 92" fill="none" stroke="#F97316" strokeWidth="2.4" />
      {/* Sea recovery curve */}
      <path d="M 88 228 Q 162 252 228 220" fill="none" stroke="#22C55E" strokeWidth="2.8" />
      <path d="M 228 220 Q 348 258 472 228" fill="none" stroke="#22C55E" strokeWidth="2.8" />
      <path d="M 226 98 L 228 220" fill="none" stroke={strokeMuted} strokeWidth="1.6" />
      <path d="M 346 138 L 472 228" fill="none" stroke={strokeMuted} strokeWidth="1.6" />

      {/* Transport Badges on Routes */}
      <g transform="translate(278 60)">
        <rect x="-14" y="-11" width="28" height="22" rx="7" fill="#1E2320" stroke="#22C55E" strokeWidth="1.4" />
        <path d="M-6 1 L3 -2 L7 0 L3 2 Z M-1 -1 L-4 -6 L-1.5 -6 L2 -1 Z M-1 1 L-4 6 L-1.5 6 L2 1 Z" fill="#F4F1EB" />
      </g>
      <g transform="translate(154 78)">
        <rect x="-14" y="-11" width="28" height="22" rx="7" fill="#1E2320" stroke="#E7B45F" strokeWidth="1.4" />
        <rect x="-7" y="-4" width="9" height="6" rx="1" fill="#E7B45F" />
        <path d="M3 -2.5 H6.5 L8 0 V2 H3 Z" fill="#F4F1EB" />
      </g>
      <g transform="translate(346 238)">
        <rect x="-14" y="-11" width="28" height="22" rx="7" fill="#1E2320" stroke="#22C55E" strokeWidth="1.4" />
        <path d="M-7 1 H7 L5 5 H-5 Z" fill="#F4F1EB" />
        <rect x="-4" y="-3" width="4" height="3.5" fill="#E7B45F" />
      </g>

      {/* Nodes */}
      {[
        { x: 88, y: 92, c: "#EF4444", label: "Supplier", ring: true },
        { x: 88, y: 228, c: "#22C55E", label: "Alt Supplier", ring: false },
        { x: 226, y: 98, c: "#F97316", label: "Component", ring: false },
        { x: 228, y: 220, c: "#E7B45F", label: "Assembly", ring: false },
        { x: 346, y: 138, c: "#F97316", label: "Product", ring: false },
        { x: 472, y: 92, c: "#E7B45F", label: "Priority Order", ring: false },
        { x: 472, y: 228, c: "#22C55E", label: "Express Order", ring: false },
      ].map((n) => (
        <g key={n.label}>
          {n.ring ? (
            <circle cx={n.x} cy={n.y} r="22" fill="none" stroke="#EF4444" strokeOpacity="0.35" strokeWidth="2" />
          ) : null}
          <circle cx={n.x} cy={n.y} r="13.5" fill={nodeFill} stroke={n.c} strokeWidth="2.8" />
          <circle cx={n.x} cy={n.y} r="5.5" fill={n.c} />
          <text x={n.x} y={n.y + 27} textAnchor="middle" fill={textFill} fontSize="11" fontWeight="600">
            {n.label}
          </text>
        </g>
      ))}
    </svg>
  );
}

/**
 * Interactive 3D multimodal supply-chain hero visualization.
 * Illustrative product preview featuring Road (Truck), Sea (Cargo Ship), and Air (Airplane)
 * transport paths integrated with supply-chain ripple and recovery states.
 */
export function HeroNetwork3D() {
  const mountRef = useRef<HTMLDivElement>(null);
  const { theme } = useTheme();
  const isDark = theme === "dark";
  const prefersReducedMotion = useReducedMotion();

  const [webglUnsupported, setWebglUnsupported] = useState(false);
  const [stageMode, setStageMode] = useState<SceneStage>("all");
  const [hoveredNode, setHoveredNode] = useState<NetworkNodeSpec | null>(null);
  const [phaseLabel, setPhaseLabel] = useState("Multimodal Logistics & Ripple View");

  const stageRef = useRef<SceneStage>("all");
  const restartClockRef = useRef(0);

  useEffect(() => {
    stageRef.current = stageMode;
  }, [stageMode]);

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({
        antialias: true,
        alpha: true,
        powerPreference: "high-performance",
      });
    } catch {
      setWebglUnsupported(true);
      return;
    }

    const width = Math.max(container.clientWidth, 280);
    const height = Math.max(container.clientHeight, 260);
    const aspect = width / height;

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(width, height);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(38, aspect, 0.1, 100);

    const updateCameraDistance = (nextAspect: number) => {
      // Scale Z from horizontal frustum fit (4.65 half-width / tan(19deg) = 13.5) so side rings never clip on mobile portrait
      const fitZ = 14.0 / Math.max(nextAspect, 0.72);
      camera.position.set(0, 0.45, Math.min(19.5, Math.max(10.6, fitZ)));
      camera.lookAt(0, 0.08, 0);
    };
    updateCameraDistance(aspect);

    // Theme-adapted lighting only; object & vehicle colors remain unified
    const ambientLight = new THREE.AmbientLight(0xffffff, isDark ? 0.85 : 1.08);
    scene.add(ambientLight);

    const keyLight = new THREE.DirectionalLight(0xfff3d9, isDark ? 1.55 : 1.35);
    keyLight.position.set(4.5, 6.2, 6.4);
    scene.add(keyLight);

    const rimLight = new THREE.DirectionalLight(0x90d9b2, isDark ? 0.65 : 0.42);
    rimLight.position.set(-5.5, -2.5, 4.5);
    scene.add(rimLight);

    const networkGroup = new THREE.Group();
    scene.add(networkGroup);

    // Restrained spatial global/orbital meridian wireframe behind network
    const orbitGroup = new THREE.Group();
    networkGroup.add(orbitGroup);

    const meridianMat = new THREE.LineBasicMaterial({
      color: isDark ? 0xe7b45f : 0x5c5b53,
      transparent: true,
      opacity: isDark ? 0.18 : 0.14,
    });
    const ringGeo1 = new THREE.TorusGeometry(2.65, 0.008, 6, 72);
    const ringWire1 = new THREE.Mesh(
      ringGeo1,
      new THREE.MeshBasicMaterial({
        color: isDark ? 0xf3d49a : 0x696b64,
        transparent: true,
        opacity: isDark ? 0.15 : 0.13,
      })
    );
    ringWire1.rotation.x = Math.PI / 2.35;
    ringWire1.rotation.y = 0.18;
    orbitGroup.add(ringWire1);

    const equatorPoints: THREE.Vector3[] = [];
    for (let i = 0; i <= 64; i++) {
      const a = (i / 64) * Math.PI * 2;
      equatorPoints.push(new THREE.Vector3(Math.cos(a) * 3.85, Math.sin(a) * 0.62, Math.sin(a) * 1.1));
    }
    const equatorGeo = new THREE.BufferGeometry().setFromPoints(equatorPoints);
    const equatorLine = new THREE.Line(equatorGeo, meridianMat);
    orbitGroup.add(equatorLine);

    const nodeLookup = new Map<string, NetworkNodeSpec>();
    NODES.forEach((n) => nodeLookup.set(n.id, n));

    interface NodeMeshRecord {
      spec: NetworkNodeSpec;
      group: THREE.Group;
      core: THREE.Mesh;
      shell: THREE.Mesh;
      collar: THREE.Mesh;
      pulseRing?: THREE.Mesh;
    }

    const nodeRecords: NodeMeshRecord[] = [];
    const pickTargets: THREE.Object3D[] = [];

    NODES.forEach((spec) => {
      const group = new THREE.Group();
      group.position.set(...spec.pos);
      group.scale.setScalar(0.001);
      networkGroup.add(group);

      const roleHex = ROLE_COLORS[spec.role];

      const core = new THREE.Mesh(
        new THREE.SphereGeometry(0.165, 24, 24),
        new THREE.MeshStandardMaterial({
          color: roleHex,
          roughness: 0.25,
          metalness: 0.18,
          emissive: roleHex,
          emissiveIntensity: spec.role === "critical" ? 0.34 : 0.16,
        })
      );
      core.userData = { nodeSpec: spec };
      group.add(core);
      pickTargets.push(core);

      const shell = new THREE.Mesh(
        new THREE.SphereGeometry(0.285, 24, 24),
        new THREE.MeshPhysicalMaterial({
          color: isDark ? 0x303832 : 0xffffff,
          transparent: true,
          opacity: isDark ? 0.34 : 0.45,
          roughness: 0.16,
          metalness: 0.05,
        })
      );
      group.add(shell);

      const collar = new THREE.Mesh(
        new THREE.TorusGeometry(0.355, 0.02, 12, 36),
        new THREE.MeshStandardMaterial({
          color: roleHex,
          roughness: 0.32,
          metalness: 0.35,
          transparent: true,
          opacity: 0.85,
        })
      );
      collar.rotation.x = Math.PI / 2.4;
      group.add(collar);

      let pulseRing: THREE.Mesh | undefined;
      if (spec.role === "critical") {
        pulseRing = new THREE.Mesh(
          new THREE.RingGeometry(0.4, 0.46, 36),
          new THREE.MeshBasicMaterial({
            color: ROLE_COLORS.critical,
            side: THREE.DoubleSide,
            transparent: true,
            opacity: 0.7,
          })
        );
        group.add(pulseRing);
      }

      nodeRecords.push({ spec, group, core, shell, collar, pulseRing });
    });

    interface EdgeRecord {
      spec: NetworkEdgeSpec;
      curve: THREE.CatmullRomCurve3;
      tubeMat: THREE.MeshStandardMaterial;
      pulse: THREE.Mesh;
      vehicle?: {
        group: THREE.Group;
        mode: TransportMode;
      };
    }

    const edgeRecords: EdgeRecord[] = [];
    const vehicleForward = new THREE.Vector3(0, 0, 1);

    EDGES.forEach((spec) => {
      const fromNode = nodeLookup.get(spec.from);
      const toNode = nodeLookup.get(spec.to);
      if (!fromNode || !toNode) return;

      const curve = createEdgeCurve(fromNode.pos, toNode.pos, spec.curveArcY, spec.curveArcZ);
      const edgeHex =
        spec.role === "recovery"
          ? ROLE_COLORS.recovery
          : spec.role === "critical"
            ? ROLE_COLORS.critical
            : spec.role === "high"
              ? ROLE_COLORS.high
              : isDark
                ? 0xc0c4ba
                : 0x696b64;

      const tubeRadius = spec.role === "critical" || spec.role === "recovery" ? 0.032 : 0.022;
      const tubeGeo = new THREE.TubeGeometry(curve, 36, tubeRadius, 8, false);
      const tubeMat = new THREE.MeshStandardMaterial({
        color: edgeHex,
        roughness: 0.36,
        metalness: 0.24,
        transparent: true,
        opacity: 0.88,
        emissive: edgeHex,
        emissiveIntensity: spec.role === "recovery" ? 0.2 : 0.12,
      });
      const tubeMesh = new THREE.Mesh(tubeGeo, tubeMat);
      networkGroup.add(tubeMesh);

      const pulse = new THREE.Mesh(
        new THREE.SphereGeometry(0.055, 10, 10),
        new THREE.MeshBasicMaterial({
          color: spec.role === "recovery" ? VEHICLE_COLORS.recovery : VEHICLE_COLORS.amber,
          transparent: true,
          opacity: 0.92,
        })
      );
      networkGroup.add(pulse);

      let vehicle: EdgeRecord["vehicle"];
      if (spec.mode === "road") {
        const group = createRoadTruckModel();
        networkGroup.add(group);
        vehicle = { group, mode: "road" };
      } else if (spec.mode === "sea") {
        const group = createCargoShipModel();
        networkGroup.add(group);
        vehicle = { group, mode: "sea" };
      } else if (spec.mode === "air") {
        const group = createAirplaneModel();
        networkGroup.add(group);
        vehicle = { group, mode: "air" };
      }

      edgeRecords.push({ spec, curve, tubeMat, pulse, vehicle });
    });

    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2(99, 99);
    let targetParallaxX = 0;
    let targetParallaxY = 0;

    const handlePointerMove = (event: PointerEvent) => {
      const rect = renderer.domElement.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      const nx = ((event.clientX - rect.left) / rect.width) * 2 - 1;
      const ny = -((event.clientY - rect.top) / rect.height) * 2 + 1;
      pointer.set(nx, ny);
      targetParallaxX = nx * 0.18;
      targetParallaxY = ny * 0.12;

      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObjects(pickTargets, false);
      if (hits.length > 0) {
        const spec = hits[0]?.object.userData?.nodeSpec as NetworkNodeSpec | undefined;
        setHoveredNode(spec ?? null);
        renderer.domElement.style.cursor = "pointer";
      } else {
        setHoveredNode(null);
        renderer.domElement.style.cursor = "default";
      }
    };

    const handlePointerLeave = () => {
      targetParallaxX = 0;
      targetParallaxY = 0;
      setHoveredNode(null);
      renderer.domElement.style.cursor = "default";
    };

    renderer.domElement.addEventListener("pointermove", handlePointerMove);
    renderer.domElement.addEventListener("pointerleave", handlePointerLeave);

    const resizeObserver = new ResizeObserver((entries) => {
      const entry = entries[0];
      if (!entry) return;
      const nextWidth = Math.max(entry.contentRect.width, 280);
      const nextHeight = Math.max(entry.contentRect.height, 260);
      const nextAspect = nextWidth / nextHeight;
      camera.aspect = nextAspect;
      updateCameraDistance(nextAspect);
      camera.updateProjectionMatrix();
      renderer.setSize(nextWidth, nextHeight);
    });
    resizeObserver.observe(container);

    let visibleOnScreen = true;
    const intersectionObserver = new IntersectionObserver(
      (entries) => {
        visibleOnScreen = entries[0]?.isIntersecting ?? true;
      },
      { threshold: 0.08 }
    );
    intersectionObserver.observe(container);

    restartClockRef.current = 0;
    let frameId = 0;
    let lastPhase = "";

    const wrapUnit = (val: number) => {
      if (!Number.isFinite(val)) return 0;
      const m = val % 1;
      const pos = m < 0 ? m + 1 : m;
      return Math.min(0.999, Math.max(0.001, pos));
    };

    const animate = (now: number) => {
      frameId = requestAnimationFrame(animate);
      if (!visibleOnScreen) return;

      if (restartClockRef.current <= 0) {
        restartClockRef.current = now;
      }

      const elapsed = prefersReducedMotion
        ? 5.8
        : Math.max(0, (now - restartClockRef.current) / 1000);
      const cycle = Math.max(0, elapsed % 12.5);
      const activeStage = stageRef.current;

      // Subtle globe ring rotation & camera parallax
      orbitGroup.rotation.z = prefersReducedMotion ? 0 : elapsed * 0.05;
      networkGroup.rotation.y += (targetParallaxX - networkGroup.rotation.y) * 0.055;
      networkGroup.rotation.x += (-targetParallaxY - networkGroup.rotation.x) * 0.055;

      // Coordinate 9-stage multimodal visual sequence
      let currentPhaseText = "Multimodal Logistics & Ripple View";
      if (activeStage === "network") {
        currentPhaseText = "Stage 1 · Air, Road & Sea Corridors Active";
      } else if (activeStage === "ripple") {
        currentPhaseText = "Stage 2 · Supplier Disruption Ripple";
      } else if (activeStage === "recovery") {
        currentPhaseText = "Stage 3 · Express Sea & Air Recovery";
      } else if (cycle < 3.4) {
        currentPhaseText = "01 · Multimodal Supply Routes Active";
      } else if (cycle < 7.8) {
        currentPhaseText = "02 · Supplier Disruption Ripple Propagation";
      } else {
        currentPhaseText = "03 · Sea & Air Recovery Path Engaged";
      }

      if (currentPhaseText !== lastPhase) {
        lastPhase = currentPhaseText;
        setPhaseLabel(currentPhaseText);
      }

      // Node scale, pulse, and stage emphasis
      nodeRecords.forEach((rec) => {
        const revealDelay = rec.spec.stageOrder * 0.12;
        const reveal = prefersReducedMotion
          ? 1
          : Math.min(1, Math.max(0, (elapsed - revealDelay) / 0.45));
        const eased = 1 - Math.pow(1 - reveal, 3);

        const rippleActive =
          activeStage === "ripple" || (activeStage === "all" && cycle >= 3.4 && cycle < 8.4);
        const recoveryActive =
          activeStage === "recovery" || (activeStage === "all" && cycle >= 7.8);

        let roleBoost = 1;
        if (rippleActive && (rec.spec.role === "critical" || rec.spec.role === "high")) {
          roleBoost = 1.14;
        } else if (recoveryActive && rec.spec.role === "recovery") {
          roleBoost = 1.16;
        }

        const scale = Math.max(0.001, eased * roleBoost);
        rec.group.scale.setScalar(scale);

        if (rec.pulseRing) {
          const ringMat = rec.pulseRing.material as THREE.MeshBasicMaterial;
          if (prefersReducedMotion) {
            rec.pulseRing.scale.setScalar(1.25);
            ringMat.opacity = 0.5;
          } else {
            const wave = (elapsed * 0.85) % 1;
            const ringScale = 1 + wave * (rippleActive ? 1.05 : 0.72);
            rec.pulseRing.scale.setScalar(ringScale);
            ringMat.opacity = (1 - wave) * (rippleActive ? 0.75 : 0.42);
          }
        }
      });

      // Edges, directional particles, and 3D Truck / Cargo Ship / Airplane movement
      edgeRecords.forEach((rec, idx) => {
        const isRippleEdge = rec.spec.role === "critical" || rec.spec.role === "high";
        const isRecoveryEdge = rec.spec.role === "recovery";

        const rippleFocus =
          activeStage === "ripple" || (activeStage === "all" && cycle >= 3.4 && cycle < 8.2);
        const recoveryFocus =
          activeStage === "recovery" || (activeStage === "all" && cycle >= 7.8);

        let opacity = 0.44;
        if (activeStage === "network") {
          opacity = 0.76;
        } else if (rippleFocus && isRippleEdge) {
          opacity = 0.94;
        } else if (recoveryFocus && isRecoveryEdge) {
          opacity = 0.96;
        } else if (isRecoveryEdge) {
          opacity = 0.62;
        }
        rec.tubeMat.opacity = opacity;

        // Edge flow particle
        const speed = isRecoveryEdge ? 0.34 : isRippleEdge ? 0.42 : 0.25;
        const particleT = wrapUnit(
          prefersReducedMotion ? 0.32 + idx * 0.08 : elapsed * speed + idx * 0.19
        );
        rec.curve.getPointAt(particleT, rec.pulse.position);
        rec.pulse.visible = opacity > 0.35;

        // Orient & move Truck, Cargo Ship, Airplane smoothly along assigned corridor curves
        if (rec.vehicle) {
          const modeSpeed =
            rec.vehicle.mode === "air"
              ? 0.24
              : rec.vehicle.mode === "road"
                ? 0.19
                : 0.15;
          const vOffset = rec.vehicle.mode === "air" ? 0.15 : rec.vehicle.mode === "sea" ? 0.38 : 0.62;
          const t = wrapUnit(prefersReducedMotion ? vOffset : elapsed * modeSpeed + vOffset);
          const pos = rec.curve.getPointAt(t);
          const tangent = rec.curve.getTangentAt(t).normalize();

          rec.vehicle.group.position.copy(pos);
          // Lift slightly above tube centerline so vehicle sits cleanly atop its path
          rec.vehicle.group.position.y += rec.vehicle.mode === "air" ? 0.08 : 0.04;
          rec.vehicle.group.quaternion.setFromUnitVectors(vehicleForward, tangent);
        }
      });

      renderer.render(scene, camera);
    };

    frameId = requestAnimationFrame(animate);

    return () => {
      cancelAnimationFrame(frameId);
      resizeObserver.disconnect();
      intersectionObserver.disconnect();
      renderer.domElement.removeEventListener("pointermove", handlePointerMove);
      renderer.domElement.removeEventListener("pointerleave", handlePointerLeave);
      renderer.dispose();
    };
  }, [isDark, prefersReducedMotion]);

  const handleStageSelect = (next: SceneStage) => {
    setStageMode(next);
    if (next === "all") {
      restartClockRef.current = 0;
    }
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
      className="glass-surface relative flex flex-col overflow-hidden rounded-2xl border border-hairline-strong p-4 shadow-card sm:p-5"
    >
      {/* Display Frame Header Chrome & Interactive Stage Switcher */}
      <div className="relative z-10 flex flex-wrap items-center justify-between gap-2.5 border-b border-hairline pb-3">
        <div className="flex items-center gap-2 text-xs font-medium text-ink">
          <span
            className="inline-flex h-2 w-2 rounded-full bg-status-feasible"
            aria-hidden="true"
          />
          <Network className="h-3.5 w-3.5 text-accent-label" aria-hidden="true" />
          <span className="truncate">{phaseLabel}</span>
        </div>

        <div className="flex flex-wrap items-center gap-1" role="group" aria-label="3D simulation stage">
          {(
            [
              { id: "network", label: "Network" },
              { id: "ripple", label: "Ripple" },
              { id: "recovery", label: "Recovery" },
            ] as const
          ).map((item) => {
            const active = stageMode === item.id;
            return (
              <button
                key={item.id}
                type="button"
                aria-pressed={active}
                onClick={() => handleStageSelect(active ? "all" : item.id)}
                className={cn(
                  "rounded-md border px-2.5 py-1 text-[10px] font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
                  active
                    ? "border-accent-border bg-accent text-accent-ink"
                    : "border-hairline bg-surface/70 text-ink-secondary hover:bg-subtle/70 hover:text-ink"
                )}
              >
                {item.label}
              </button>
            );
          })}
          <button
            type="button"
            onClick={() => handleStageSelect("all")}
            title="Replay multimodal sequence"
            aria-label="Replay 3D sequence"
            className="rounded-md border border-hairline bg-surface/70 p-1.5 text-ink-secondary transition-colors hover:bg-subtle/70 hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          >
            <RotateCcw className="h-3 w-3" aria-hidden="true" />
          </button>
        </div>
      </div>

      {/* Contained Seamless 3D Viewport */}
      <div
        className="relative my-3 h-[300px] w-full overflow-hidden rounded-xl border border-hairline sm:h-[360px]"
        style={{
          background: isDark
            ? "radial-gradient(68% 66% at 50% 48%, rgba(231, 180, 95, 0.08) 0%, rgba(14, 13, 12, 0.96) 100%)"
            : "radial-gradient(68% 66% at 50% 48%, rgba(231, 180, 95, 0.14) 0%, rgba(253, 252, 252, 0.94) 100%)",
        }}
      >
        {webglUnsupported ? (
          <div className="flex h-full items-center justify-center p-4">
            <HeroGraphFallback isDark={isDark} />
          </div>
        ) : (
          <div
            ref={mountRef}
            role="img"
            aria-label="Interactive 3D multimodal supply-chain network with road truck, sea ship, and airplane routes"
            className="h-full w-full"
          />
        )}

        {hoveredNode ? (
          <div className="glass-surface pointer-events-none absolute left-3 top-3 rounded-lg border border-hairline-strong px-3 py-1.5 text-xs text-ink shadow-sm">
            <span className="font-semibold">{hoveredNode.label}</span>
            <span className="ml-2 text-[10px] font-semibold uppercase tracking-wider text-accent-label">
              {hoveredNode.tier}
            </span>
          </div>
        ) : null}
      </div>

      {/* Aligned Monitor Bottom Bar: Tier Flow + Transport Modes + Severity Legend */}
      <div className="relative flex flex-wrap items-center justify-between gap-2 border-t border-hairline pt-3 text-[11px] text-ink-muted">
        <span className="inline-flex items-center gap-1.5">
          <Layers className="h-3.5 w-3.5 text-accent-label" aria-hidden="true" />
          <span>Supplier → Component → Product → Order</span>
        </span>

        <div className="flex flex-wrap items-center gap-3">
          <span className="inline-flex items-center gap-1 text-ink-secondary">
            <Truck className="h-3 w-3 text-accent-label" aria-hidden="true" />
            Road
          </span>
          <span className="inline-flex items-center gap-1 text-ink-secondary">
            <Ship className="h-3 w-3 text-status-feasible" aria-hidden="true" />
            Sea
          </span>
          <span className="inline-flex items-center gap-1 text-ink-secondary">
            <Plane className="h-3 w-3 text-ink" aria-hidden="true" />
            Air
          </span>
          <span aria-hidden="true" className="text-hairline-strong">
            |
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-status-danger" aria-hidden="true" />
            Ripple
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-status-feasible" aria-hidden="true" />
            Recovery
          </span>
        </div>
      </div>
    </motion.div>
  );
}

export default HeroNetwork3D;
