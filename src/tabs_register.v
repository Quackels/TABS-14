'default_nettype none

module tabs_register #( 
    parameter WIDTH = 16 
)(
    input wire clk, 
    input wire rst_n,
    input wire we, 
    input wire [WIDTH-1:0] d,
    output reg [WIDTH-1:0] q,
); 

    always @(posedge clk) begin
        if (!rst_n)
            q <= {WIDTH{1'b0}};
        else if (we) 
            q <= d;
     end
    
endmodule 