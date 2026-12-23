#include "helper.h"
#include "monitor.h"
#include "reg.h"

extern uint32_t instr;
extern char assembly[80];

/* decode R-type instruction */
static void decode_r_type(uint32_t instr) {

	op_src1->type = OP_TYPE_REG;
	op_src1->reg = (instr & RS_MASK) >> (RT_SIZE + IMM_SIZE);
	op_src1->val = reg_w(op_src1->reg);

	op_src2->type = OP_TYPE_REG;
	op_src2->reg = (instr & RT_MASK) >> (RD_SIZE + SHAMT_SIZE + FUNC_SIZE);
	op_src2->val = reg_w(op_src2->reg);

	op_dest->type = OP_TYPE_REG;
	op_dest->reg = (instr & RD_MASK) >> (SHAMT_SIZE + FUNC_SIZE);
}

make_helper(sll) {

	uint32_t rt = (instr & RT_MASK) >> (RD_SIZE + SHAMT_SIZE + FUNC_SIZE);
	uint32_t rd = (instr & RD_MASK) >> (SHAMT_SIZE + FUNC_SIZE);
	uint32_t shamt = (instr & SHAMT_MASK) >> FUNC_SIZE;

	write_reg(rd, reg_w(rt) << shamt);
	if(instr == 0) {
		sprintf(assembly, "nop");
	}
	else {
		sprintf(assembly, "sll   %s,   %s,   0x%02x", REG_NAME(rd), REG_NAME(rt), shamt);
	}
}

make_helper(sllv) {

	decode_r_type(instr);
	write_reg(op_dest->reg, op_src2->val << (op_src1->val & 0x1f));
	sprintf(assembly, "sllv  %s,   %s,   %s", REG_NAME(op_dest->reg), REG_NAME(op_src2->reg), REG_NAME(op_src1->reg));
}

make_helper(add) {

	decode_r_type(instr);
	uint32_t res = op_src1->val + op_src2->val;
	bool overflow = (((op_src1->val ^ res) & (op_src2->val ^ res)) >> 31) != 0;
	if(overflow) {
		printf("Integer overflow in add at $pc = 0x%08x\n", cpu.pc);
	}
	else {
		write_reg(op_dest->reg, res);
	}
	sprintf(assembly, "add   %s,   %s,   %s", REG_NAME(op_dest->reg), REG_NAME(op_src1->reg), REG_NAME(op_src2->reg));
}

make_helper(addu) {

	decode_r_type(instr);
	write_reg(op_dest->reg, op_src1->val + op_src2->val);
	sprintf(assembly, "addu  %s,   %s,   %s", REG_NAME(op_dest->reg), REG_NAME(op_src1->reg), REG_NAME(op_src2->reg));
}

make_helper(and) {

	decode_r_type(instr);
	write_reg(op_dest->reg, op_src1->val & op_src2->val);
	sprintf(assembly, "and   %s,   %s,   %s", REG_NAME(op_dest->reg), REG_NAME(op_src1->reg), REG_NAME(op_src2->reg));
}

make_helper(or) {

	decode_r_type(instr);
	write_reg(op_dest->reg, op_src1->val | op_src2->val);
	sprintf(assembly, "or    %s,   %s,   %s", REG_NAME(op_dest->reg), REG_NAME(op_src1->reg), REG_NAME(op_src2->reg));
}

make_helper(xor) {

	decode_r_type(instr);
	write_reg(op_dest->reg, op_src1->val ^ op_src2->val);
	sprintf(assembly, "xor   %s,   %s,   %s", REG_NAME(op_dest->reg), REG_NAME(op_src1->reg), REG_NAME(op_src2->reg));
}
